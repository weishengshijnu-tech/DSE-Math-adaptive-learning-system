"""
IRT adaptive engine for DSE Math (3PL, 4-option MCQ → c = 0.25).

- Ability: grid posterior (EAP) over the student's answer history, with optional
  recency weighting so the estimate keeps tracking a student who is improving.
- Cross-topic prior: a new topic starts from what the student's other topics say.
- Pass decision support: P(theta >= threshold) from the posterior.
- Item difficulty: b from a population correct rate; field calibration of b (MAP).
- Next difficulty: the b that maximises Fisher information at the current theta.
"""

import math


class DSEAdaptiveEngine:
    """Item Response Theory engine supporting 1PL / 2PL / 3PL."""

    # theta grid for the posterior: [-4, 4] in steps of 0.1
    GRID = [round(-4.0 + 0.1 * i, 1) for i in range(81)]

    def __init__(
        self,
        prior_mean: float = 0.0,
        prior_sd: float = 1.0,
        default_guessing: float = 0.0,  # 0.0 keeps 1PL compat; use 0.25 for DSE MCQ
    ):
        self.PRIOR_MEAN = prior_mean
        self.PRIOR_SD = prior_sd
        self.PRIOR_VAR = prior_sd ** 2
        self.DEFAULT_GUESSING = default_guessing

    # ── core IRT maths ────────────────────────────────────────────────
    def get_expected_score(
        self,
        theta: float,
        difficulty_b: float,
        discrimination_a: float = 1.0,
        guessing_c: float = None,
    ) -> float:
        """
        3PL: P = c + (1-c) / (1 + exp(-a*(theta - b)))
        Falls back to 1PL when a=1, c=0.
        DSE Paper2 is 4-option MCQ → c=0.25 recommended.
        """
        if guessing_c is None:
            guessing_c = self.DEFAULT_GUESSING
        # clamp to avoid overflow
        z = discrimination_a * (theta - difficulty_b)
        # numerical stability for large |z|
        if z < -30:
            logistic = 0.0
        elif z > 30:
            logistic = 1.0
        else:
            logistic = 1.0 / (1.0 + math.exp(-z))
        return guessing_c + (1.0 - guessing_c) * logistic

    def get_information(
        self,
        theta: float,
        difficulty_b: float,
        discrimination_a: float = 1.0,
        guessing_c: float = None,
    ) -> float:
        """
        Fisher information I(theta) for 3PL.
        I = a^2 * (P-c)^2 * (1-P) / ((1-c)^2 * P)
        For 1PL (c=0): I = P*(1-P)
        """
        if guessing_c is None:
            guessing_c = self.DEFAULT_GUESSING
        p = self.get_expected_score(theta, difficulty_b, discrimination_a, guessing_c)
        # guard edges
        if p <= 1e-9 or p >= 1 - 1e-9:
            return 1e-9
        if guessing_c == 0:
            return (discrimination_a ** 2) * p * (1 - p)
        # 3PL
        return (discrimination_a ** 2) * ((p - guessing_c) ** 2) * (1 - p) / (((1 - guessing_c) ** 2) * p)

    def get_standard_error(
        self,
        theta: float,
        difficulty_b: float,
        discrimination_a: float = 1.0,
        guessing_c: float = None,
        prior_var: float = None,
    ) -> float:
        """SE = 1 / sqrt(I + 1/prior_var) with Bayesian prior."""
        if prior_var is None:
            prior_var = self.PRIOR_VAR
        info = self.get_information(theta, difficulty_b, discrimination_a, guessing_c)
        # posterior information = Fisher + prior precision
        post_info = info + 1.0 / prior_var
        return 1.0 / math.sqrt(max(post_info, 1e-9))

    # ── ability: grid posterior ───────────────────────────────────────
    def estimate_theta_eap(
        self,
        responses: list[bool],
        difficulties: list[float],
        discriminations: list[float] = None,
        guessings: list[float] = None,
        prior_mean: float = None,
        prior_sd: float = None,
        recency: float = 1.0,
    ) -> dict:
        """
        Posterior of theta given the answer history, computed directly on GRID.

        responses / difficulties are ordered oldest first. `recency` < 1 discounts
        older answers: the k-th most recent answer has weight recency**k, so the
        estimate follows a student whose ability is changing.

        Returns {theta, se, density}: posterior mean (clamped to [-3, 3], not
        rounded), posterior SD, and the normalised posterior over GRID.
        No iteration, so nothing can fail to converge.
        """
        if prior_mean is None:
            prior_mean = self.PRIOR_MEAN
        if prior_sd is None:
            prior_sd = self.PRIOR_SD
        n = len(responses)
        if discriminations is None:
            discriminations = [1.0] * n
        if guessings is None:
            guessings = [self.DEFAULT_GUESSING] * n

        grid = self.GRID
        logp = [-((t - prior_mean) ** 2) / (2.0 * prior_sd * prior_sd) for t in grid]
        for i, (x, b, a, c) in enumerate(zip(responses, difficulties, discriminations, guessings)):
            w = recency ** (n - 1 - i)
            for k, t in enumerate(grid):
                p = min(max(self.get_expected_score(t, b, a, c), 1e-9), 1 - 1e-9)
                logp[k] += w * math.log(p if x else 1.0 - p)

        top = max(logp)
        density = [math.exp(v - top) for v in logp]
        total = sum(density)
        density = [d / total for d in density]
        if n == 0:
            # the prior itself: report it exactly rather than its grid approximation
            return {"theta": max(-3.0, min(3.0, prior_mean)), "se": prior_sd, "density": density}
        mean = sum(t * d for t, d in zip(grid, density))
        var = sum((t - mean) ** 2 * d for t, d in zip(grid, density))
        return {"theta": max(-3.0, min(3.0, mean)), "se": math.sqrt(var), "density": density}

    def probability_at_least(self, estimate: dict, threshold: float) -> float:
        """
        P(theta >= threshold) under the posterior returned by estimate_theta_eap.
        Each grid point stands for the 0.1-wide bin around it, so the bin the
        threshold falls in counts in proportion to the part above the threshold.
        """
        half = 0.05
        return sum(
            d * min(1.0, max(0.0, (t + half - threshold) / (2 * half)))
            for t, d in zip(self.GRID, estimate["density"])
        )

    def general_ability(self, estimates: list[tuple[float, float]], rho: float = 0.6):
        """
        Posterior (mean, sd) of the student-level ability g in theta_topic = g + e.

        g ~ N(0, rho) across students; e ~ N(0, 1 - rho) is the topic-specific part.
        estimates: [(theta, se)] per topic, each estimated on its own data under the
        N(0, 1) prior. Each one is un-shrunk back to a data-only estimate and combined
        by precision. Returns None when no topic carries information.
        """
        precision, weighted, used = 1.0 / rho, 0.0, 0
        for theta, se in estimates:
            s2 = se * se
            if s2 >= 0.98:  # essentially unmeasured
                continue
            data_var = s2 / (1.0 - s2)  # variance of the data-only estimate
            # undo the shrinkage toward 0; an all-correct / all-wrong topic stays on the theta scale
            data_theta = max(-3.0, min(3.0, theta / (1.0 - s2)))
            w = 1.0 / ((1.0 - rho) + data_var)
            precision += w
            weighted += w * data_theta
            used += 1
        if not used:
            return None
        return weighted / precision, math.sqrt(1.0 / precision)

    def cross_topic_prior(self, estimates: list[tuple[float, float]], rho: float = 0.6) -> tuple[float, float]:
        """
        Prior (mean, sd) for one topic from the same student's other topics:
        the posterior of g (general_ability) plus the topic-specific variance 1 - rho.
        With no usable estimate this is N(0, 1).
        """
        g = self.general_ability(estimates, rho)
        if g is None:
            return 0.0, 1.0
        g_mean, g_sd = g
        return g_mean, math.sqrt(g_sd * g_sd + (1.0 - rho))

    # ── student-facing summaries ──────────────────────────────────────
    @staticmethod
    def normal_cdf(x: float) -> float:
        return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

    def answers_to_reach(
        self,
        responses: list[bool],
        difficulties: list[float],
        discriminations: list[float] = None,
        guessings: list[float] = None,
        threshold: float = 0.3,
        confidence: float = 0.8,
        min_count: int = 0,
        recency: float = 1.0,
        guessing_c: float = 0.25,
        cap: int = 30,
    ):
        """
        Fewest further answers, all correct, that would take P(theta >= threshold) to
        `confidence` with at least `min_count` answers in total. Each added question sits
        at the information-optimal b for the current estimate (as adaptive selection
        does), with a=1 and c=guessing_c. Prior N(0, 1), the same posterior as
        estimate_theta_eap(recency=...). 0 when already there; None if more than `cap`.
        """
        n = len(responses)
        if discriminations is None:
            discriminations = [1.0] * n
        if guessings is None:
            guessings = [self.DEFAULT_GUESSING] * n
        grid = self.GRID
        prior = [-(t * t) / 2.0 for t in grid]
        like = [0.0] * len(grid)
        for x, b, a, c in zip(responses, difficulties, discriminations, guessings):
            for k, t in enumerate(grid):
                p = min(max(self.get_expected_score(t, b, a, c), 1e-9), 1 - 1e-9)
                like[k] = recency * like[k] + math.log(p if x else 1.0 - p)

        def posterior():
            logp = [a + b for a, b in zip(prior, like)]
            top = max(logp)
            d = [math.exp(v - top) for v in logp]
            z = sum(d)
            d = [v / z for v in d]
            return {"theta": sum(t * v for t, v in zip(grid, d)), "density": d}

        for extra in range(cap + 1):
            est = posterior()
            if n + extra >= min_count and self.probability_at_least(est, threshold) >= confidence:
                return extra
            b = self.get_next_difficulty(est["theta"], 1.0, guessing_c)
            for k, t in enumerate(grid):
                p = min(max(self.get_expected_score(t, b, 1.0, guessing_c), 1e-9), 1 - 1e-9)
                like[k] = recency * like[k] + math.log(p)
        return None

    def difficulty_for_success(self, theta: float, success: float, discrimination_a: float = 1.0,
                               guessing_c: float = 0.25) -> float:
        """The b at which a student at theta answers correctly with probability `success`."""
        c = min(max(guessing_c, 0.0), 0.5)
        q = min(max((success - c) / (1.0 - c), 0.05), 0.95)  # success above the guessing floor
        b = theta - math.log(q / (1.0 - q)) / max(discrimination_a, 0.1)
        return round(max(-3.0, min(3.0, b)), 2)

    # Approximate share of HKDSE Mathematics (Compulsory Part) candidates at or above each
    # level. From memory of published HKEAA results, not an official table: a rough guide.
    DSE_LEVEL_TOP_SHARE = [("5**", 0.025), ("5*", 0.08), ("5", 0.16), ("4", 0.35),
                           ("3", 0.57), ("2", 0.78), ("1", 0.92)]

    def dse_level_for_percentile(self, percentile: float) -> str:
        """Level band of a candidate at `percentile` (0-1, share of the cohort below them)."""
        top = 1.0 - percentile
        for level, share in self.DSE_LEVEL_TOP_SHARE:
            if top <= share:
                return level
        return "U"

    # ── item difficulty from a population correct rate ────────────────
    def _population_correct_rate(self, difficulty_b: float, guessing_c: float) -> float:
        """Share of a theta ~ N(0, 1) population answering an item of difficulty b correctly."""
        weights = [math.exp(-t * t / 2.0) for t in self.GRID]
        hit = sum(w * self.get_expected_score(t, difficulty_b, 1.0, guessing_c) for t, w in zip(self.GRID, weights))
        return hit / sum(weights)

    def b_from_correct_rate(self, rate: float, guessing_c: float = 0.25) -> float:
        """
        The b at which a theta ~ N(0, 1) population answers correctly at `rate` (0-1).
        Bisection; clamped to [-3, 3] (a rate at or below the guessing floor gives 3).
        """
        lo, hi = -3.0, 3.0
        if rate >= self._population_correct_rate(lo, guessing_c):
            return lo
        if rate <= self._population_correct_rate(hi, guessing_c):
            return hi
        for _ in range(40):
            mid = (lo + hi) / 2.0
            if self._population_correct_rate(mid, guessing_c) > rate:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0

    # ── batch MAP (used for item calibration) ─────────────────────────
    def estimate_theta_map(
        self,
        responses: list[bool],
        difficulties: list[float],
        discriminations: list[float] = None,
        guessings: list[float] = None,
        prior_mean: float = None,
        prior_sd: float = None,
        max_iter: int = 25,
        tol: float = 1e-4,
    ) -> dict:
        """
        Batch MAP/MLE via Newton-Raphson over full response history.

        Solves for theta that maximises log L + log Prior.

        Returns {theta, se, iterations, converged}
        """
        if not responses:
            return {"theta": self.PRIOR_MEAN, "se": self.PRIOR_SD, "iterations": 0, "converged": True}

        n = len(responses)
        if discriminations is None:
            discriminations = [1.0] * n
        if guessings is None:
            guessings = [self.DEFAULT_GUESSING] * n
        if prior_mean is None:
            prior_mean = self.PRIOR_MEAN
        if prior_sd is None:
            prior_sd = math.sqrt(self.PRIOR_VAR)

        prior_var = prior_sd ** 2
        theta = prior_mean  # start at prior

        for it in range(1, max_iter + 1):
            first_deriv = 0.0  # d/dθ log posterior
            second_deriv = 0.0  # d²/dθ² log posterior (negative)

            for x, b, a, c in zip(responses, difficulties, discriminations, guessings):
                p = self.get_expected_score(theta, b, a, c)
                # avoid extremes
                p = min(max(p, 1e-6), 1 - 1e-6)
                # For 3PL, likelihood derivatives include c; use general form:
                # d logL/dθ = a*(X-P)*(P-c) / ((1-c)*P)   ; for c=0 simplifies to a*(X-P)
                if c == 0:
                    first_deriv += a * (x - p)
                    second_deriv -= (a ** 2) * p * (1 - p)
                else:
                    # 3PL gradient
                    if x == 1:
                        # log P
                        first_deriv += a * (p - c) * (1 - p) / ((1 - c) * p)
                    else:
                        # log (1-P)
                        first_deriv += -a * (p - c) / (1 - c)
                    # Fisher approximation for second deriv
                    info = self.get_information(theta, b, a, c)
                    second_deriv -= info

            # prior contribution
            first_deriv += -(theta - prior_mean) / prior_var
            second_deriv -= 1.0 / prior_var

            if abs(second_deriv) < 1e-9:
                break
            delta = first_deriv / second_deriv  # Newton step = -g/H, H negative so delta = g/H
            theta_new = theta - delta  # since second_deriv negative, this is +

            # clamp step to avoid divergence
            theta_new = max(-4.0, min(4.0, theta_new))
            # damping for 3PL instability
            if abs(theta_new - theta) > 1.0:
                theta_new = theta + math.copysign(1.0, theta_new - theta)

            if abs(theta_new - theta) < tol:
                theta = theta_new
                break
            theta = theta_new

        theta = max(-3.0, min(3.0, round(theta, 2)))
        # posterior SE from curvature
        # recompute total information at final theta
        total_info = sum(self.get_information(theta, b, a, c) for b, a, c in zip(difficulties, discriminations, guessings))
        se = 1.0 / math.sqrt(max(total_info + 1.0 / prior_var, 1e-9))
        return {"theta": theta, "se": round(se, 3), "iterations": it, "converged": abs(delta) < tol if 'delta' in locals() else True}

    # backward alias
    estimate_theta_mle = estimate_theta_map

    def estimate_b_map(
        self,
        responses: list[bool],
        thetas: list[float],
        prior_mean: float,
        prior_sd: float = 0.5,
        discrimination_a: float = 1.0,
        guessing_c: float = 0.25,
    ) -> dict:
        """
        Item calibration: MAP estimate of one item's difficulty b, holding each
        respondent's ability fixed at the theta they had when answering.

        P depends only on (theta - b), so with x = -b and "difficulties" -theta_i
        this is exactly the theta MAP problem: reuse estimate_theta_map and negate.
        Prior N(prior_mean, prior_sd^2) — the four-level anchor keeps b near the
        teacher/AI label until enough answers pull it away.

        Returns {b, se, n}
        """
        n = len(responses)
        if n == 0:
            return {"b": round(prior_mean, 2), "se": prior_sd, "n": 0}
        est = self.estimate_theta_map(
            responses,
            [-t for t in thetas],
            discriminations=[discrimination_a] * n,
            guessings=[guessing_c] * n,
            prior_mean=-prior_mean,
            prior_sd=prior_sd,
        )
        return {"b": -est["theta"], "se": est["se"], "n": n}

    def get_next_difficulty(
        self,
        theta: float,
        discrimination_a: float = 1.0,
        guessing_c: float = None,
    ) -> float:
        """
        Information-maximised difficulty.
        For 1PL/2PL: b* = theta
        For 3PL (c>0): b* = theta - (1/a) * ln( L*/(1-L*) ), where L* = [1-4c+sqrt(1+8c)]/[4(1-c)]
        → for c=0.25, b* ≈ theta - 0.312/a  (slightly easier than theta gives more info)
        """
        if guessing_c is None:
            guessing_c = self.DEFAULT_GUESSING
        if guessing_c and guessing_c != 0:
            # optimal L*
            # guard c close to 1
            c = min(max(guessing_c, 0.0), 0.5)
            L_star = (1 - 4 * c + math.sqrt(1 + 8 * c)) / (4 * (1 - c))
            L_star = min(max(L_star, 0.05), 0.95)
            correction = math.log(L_star / (1 - L_star)) / max(discrimination_a, 0.1)
            b_opt = theta - correction
        else:
            b_opt = theta
        return round(max(-3.0, min(3.0, b_opt)), 2)

    def get_mastery(self, theta: float) -> float:
        """
        Convert theta to 0-100 mastery.

        Mastery is the "knows it" part of the same 3PL model used for updates,
        (P - c) / (1 - c) = logistic(a*(theta - b)), evaluated at a reference item
        a=1, b=0 — i.e. the guess-free chance of solving a mid-difficulty question.
        """
        p = self.get_expected_score(theta, 0.0, 1.0, 0.0)
        return round(p * 100, 1)

    @staticmethod
    def confidence_band(se: float) -> str:
        """
        How far to trust a θ whose posterior SD is `se`.

        With adaptive item choice the SD falls from 1.0 (nothing answered) to about
        0.68 after 10 answers, 0.57 after 20 and 0.49 after 40; recency weighting
        keeps it from going much below 0.4.
        """
        return "high" if se < 0.5 else "medium" if se < 0.7 else "low"

    # ── session evaluation ────────────────────────────────────────────
    def evaluate_session(
        self,
        correct_count: int,
        total: int,
        theta_before: float = None,
        theta_after: float = None,
        avg_se: float = None,
    ) -> dict:
        """
        Session feedback rating from this session's accuracy (plus theta gain & SE).
        It is feedback only — whether the topic is passed is decided from the posterior.

        Returns {action, accuracy, theta_gain, se, confidence, message}
        Actions: EXCELLENT | GOOD | NEEDS_PRACTICE
        """
        accuracy = correct_count / total if total > 0 else 0
        acc_pct = round(accuracy * 100, 1)

        # base decision on accuracy (keeps original contract)
        if accuracy >= 0.90:
            action = "EXCELLENT"
            base_msg = f"正確率達 {accuracy*100:.0f}%！表現優異！"
        elif accuracy >= 0.70 and theta_before is not None and theta_after is not None and (theta_after - theta_before) > 0.3:
            # edge case: 70-90% but strong theta gain → encourage
            action = "GOOD"
            base_msg = f"正確率 {accuracy*100:.0f}%，能力值提升顯著 (+{theta_after-theta_before:.2f})，接近掌握！"
        else:
            action = "NEEDS_PRACTICE"
            base_msg = f"正確率為 {accuracy*100:.0f}%，建議鞏固本章節薄弱環節。"

        # Backwards-compatible: original tests expect only EXCELLENT vs NEEDS_PRACTICE
        # Map GOOD → NEEDS_PRACTICE for API contract unless caller opts into enriched
        # We keep GOOD distinct but treat as non-EXCELLENT; frontend can handle both.
        # For strict 90% gating of unlock, check `accuracy >=0.90` separately.

        result = {
            "action": action,
            "accuracy": acc_pct,
            "message": base_msg,
        }
        if theta_before is not None and theta_after is not None:
            result["theta_before"] = theta_before
            result["theta_after"] = theta_after
            result["theta_gain"] = round(theta_after - theta_before, 2)
        if avg_se is not None:
            result["se"] = round(avg_se, 3)
            result["confidence"] = self.confidence_band(avg_se)

        # Keep original keys so old clients still work
        return result

    # ── utilities ───────────────────────────────────────────────────
    def theta_to_cefr(self, theta: float) -> str:
        """Optional: map theta to DSE level intuition."""
        if theta < -1.5:
            return "Level 1-2"
        if theta < -0.5:
            return "Level 3"
        if theta < 0.5:
            return "Level 4"
        if theta < 1.5:
            return "Level 5"
        return "Level 5* / 5**"


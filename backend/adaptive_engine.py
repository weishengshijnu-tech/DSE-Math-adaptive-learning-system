"""
Optimized IRT Adaptive Engine for DSE Math — 1PL/2PL/3PL + Bayesian + Information-based.

Backward-compatible with original 1PL API but introduces:
- 3PL guessing correction (c=0.25 for 4-option MCQ)
- 2PL discrimination (a)
- Fisher-information adaptive step & Bayesian shrinkage toward prior N(0,1)
- MLE/MAP batch estimation via Newton-Raphson
- Std-error & confidence interval
- Information-maximised next difficulty (optimum b for 3PL)
- Enriched session evaluation (accuracy + theta gain + SE)

Original 1PL formulas remain the default (a=1, c=0) so existing tests pass.
"""

import math


class DSEAdaptiveEngine:
    """Item Response Theory engine supporting 1PL / 2PL / 3PL."""

    def __init__(
        self,
        k_factor: float = 0.4,
        prior_mean: float = 0.0,
        prior_sd: float = 1.0,
        default_guessing: float = 0.0,  # 0.0 keeps 1PL compat; use 0.25 for DSE MCQ
        decay_rate: float = 0.08,
        k_min: float = 0.15,
    ):
        self.K_FACTOR = k_factor
        self.PRIOR_MEAN = prior_mean
        self.PRIOR_SD = prior_sd
        self.PRIOR_VAR = prior_sd ** 2
        self.DEFAULT_GUESSING = default_guessing
        self.DECAY_RATE = decay_rate
        # Floor on the step size: ability is expected to grow with practice,
        # so the estimate must keep tracking instead of freezing after many answers.
        self.K_MIN = k_min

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

    def get_standard_error_from_items(
        self,
        theta: float,
        items: list[tuple[float, float, float]],
        prior_var: float = None,
    ) -> float:
        """
        Posterior SE over every answered item: SE = 1 / sqrt(sum_i I_i(theta) + 1/prior_var).
        items: [(b, a, c), ...]. With no items this is the prior SD.
        """
        if prior_var is None:
            prior_var = self.PRIOR_VAR
        total_info = sum(self.get_information(theta, b, a, c) for b, a, c in items)
        return 1.0 / math.sqrt(max(total_info + 1.0 / prior_var, 1e-9))

    # ── theta update ────────────────────────────────────────────────
    def update_theta(
        self,
        current_theta: float,
        question_difficulty: float,
        is_correct: bool,
        discrimination_a: float = 1.0,
        guessing_c: float = None,
        attempts: int = 0,
    ) -> float:
        """
        Online update: one stochastic-gradient step on the 3PL log-likelihood.

        theta += K_eff * d logL/d theta, where the 3PL score is
            a * (X - P) * (P - c) / ((1 - c) * P)
        - Its expectation is zero at the true theta, so the estimate is unbiased
          (an ad-hoc asymmetric residual scaling would drift theta downwards).
        - Guessing is handled by the likelihood itself: a correct answer on an item
          far above theta (P close to c) moves theta very little.
        - For c=0 it reduces to the familiar a * (X - P).
        Step size: K_eff = max(K_MIN, K / (1 + decay*attempts)) — large early,
        then floored so ability can keep growing with practice.

        The raw value is returned (clamped to [-3, 3], not rounded): with a small
        step, per-update rounding would erase the change. Round only for display.
        """
        if guessing_c is None:
            guessing_c = self.DEFAULT_GUESSING

        actual = 1.0 if is_correct else 0.0
        expected = self.get_expected_score(current_theta, question_difficulty, discrimination_a, guessing_c)
        expected = min(max(expected, 1e-6), 1 - 1e-6)

        k_eff = max(self.K_MIN, self.K_FACTOR / (1.0 + self.DECAY_RATE * max(0, attempts)))

        if guessing_c:
            score = discrimination_a * (actual - expected) * (expected - guessing_c) / ((1.0 - guessing_c) * expected)
        else:
            score = discrimination_a * (actual - expected)

        new_theta = current_theta + k_eff * score
        return max(-3.0, min(3.0, new_theta))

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
        More accurate than sequential SGD for reporting and for next-difficulty decisions
        after a session.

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

        # Use sequential estimate as warm start if available? caller can pass mean difficulties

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
        Enriched evaluation: primary threshold 90% accuracy, secondary signals from theta gain & SE.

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
            # confidence band
            result["confidence"] = "high" if avg_se < 0.35 else "medium" if avg_se < 0.6 else "low"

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


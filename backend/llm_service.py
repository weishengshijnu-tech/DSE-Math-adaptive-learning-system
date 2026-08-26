"""
LLM service - calls DeepSeek (or any OpenAI-compatible endpoint) to generate
DSE-style multiple-choice questions.
"""

import base64
import json
import os
import re
import time
import uuid
from typing import Optional

import requests


def _extract_json(text: str) -> dict:
    """Extract and parse JSON from LLM output, handling common issues.

    Tries multiple strategies:
    1. Direct parse
    2. Extract from ```json ... ``` code block
    3. Brace-counting to find complete JSON object
    4. Fix trailing commas and retry
    """
    text = text.strip()

    # Strategy 1: direct parse
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        pass

    # Strategy 2: extract from code block
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except (json.JSONDecodeError, ValueError):
            pass

    # Strategy 3: brace/bracket counting to find complete JSON object or array
    def _find_json_structure(open_ch, close_ch):
        start = text.find(open_ch)
        if start == -1:
            return None
        depth = 0
        in_str = False
        escape = False
        for i in range(start, len(text)):
            c = text[i]
            if escape:
                escape = False
                continue
            if c == "\\":
                escape = True
                continue
            if c == '"' and not escape:
                in_str = not in_str
                continue
            if in_str:
                continue
            if c == open_ch:
                depth += 1
            elif c == close_ch:
                depth -= 1
                if depth == 0:
                    candidate = text[start:i + 1]
                    try:
                        return json.loads(candidate)
                    except (json.JSONDecodeError, ValueError):
                        # Strategy 4: fix trailing commas
                        fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
                        try:
                            return json.loads(fixed)
                        except (json.JSONDecodeError, ValueError):
                            return None
        return None

    # Try object first, then array
    result = _find_json_structure("{", "}")
    if result is not None:
        return result
    result = _find_json_structure("[", "]")
    if result is not None:
        return result

    raise ValueError(f"無法從 AI 回覆中提取有效 JSON")


class LLMService:
    """Wrapper around an OpenAI-compatible chat completion API."""

    def __init__(self, api_url: str, api_key: str, model_name: str):
        # Auto-append /chat/completions if missing (OpenAI-compatible convention)
        if not api_url.rstrip("/").endswith("/chat/completions"):
            api_url = api_url.rstrip("/") + "/chat/completions"
        self.api_url = api_url
        self.api_key = api_key
        self.model_name = model_name

    # -- public API --
    def generate_questions(
        self,
        knowledge_code: str,
        topic_name: str,
        core_points: list[str],
        difficulty: str,
        count: int = 5,
        lang: str = "zh-HK",
        examples: list[dict] | None = None,
    ) -> Optional[list[dict]]:
        """Generate DSE-style MCQs using the LLM.  Returns None on failure.

        Args:
            examples: Optional list of real DSE question dicts to use as style references.
        """

        if lang == "en":
            system_prompt = (
                "You are a senior question setter for the HKEAA (Hong Kong Examinations "
                "and Assessment Authority) Mathematics Compulsory Part Paper 2 (MCQ).\n\n"
                "Task:\n"
                "Generate realistic DSE-style MCQs based on the given topic code and "
                "target difficulty.\n\n"
                "Constraints:\n"
                "1. No story-based or life-context descriptions. Keep question stems "
                "concise, rigorous, and math-focused.\n"
                "2. Distractors (wrong options) must be based on common student errors "
                "(e.g. missing equals sign in discriminant, forgetting to take square "
                "root, sign errors when transposing).\n"
                "3. All math formulas must use LaTeX format (inline $...$, display $$...$$).\n"
                "4. CRITICAL KaTeX syntax rules (follow EXACTLY):\n"
                "   - Fractions: $\\\\frac{a}{b}$ (double backslash in JSON)\n"
                "   - Superscript: $x^{2}$, Subscript: $a_{1}$\n"
                "   - Square root: $\\\\sqrt{x}$, $\\\\sqrt[3]{x}$\n"
                "   - Greek: $\\\\alpha$, $\\\\beta$, $\\\\theta$, $\\\\pi$\n"
                "   - Operators: $\\\\times$, $\\\\div$, $\\\\pm$, $\\\\mp$\n"
                "   - Inequalities: $\\\\leq$, $\\\\geq$, $\\\\neq$\n"
                "   - Trig: $\\\\sin$, $\\\\cos$, $\\\\tan$\n"
                "   - Log: $\\\\log$, $\\\\ln$\n"
                "   - Absolute: $|x|$\n"
                "   - NEVER use raw Unicode math symbols (× ÷ ± ≤ ≥ √). Always use LaTeX commands.\n"
                "   - Ensure all braces are balanced: $\\\\frac{num}{den}$ not $\\\\frac{num}{den$\n"
                "   - CRITICAL: Never use \\\\) inside math delimiters. "
                "A closing parenthesis `)` inside $...$ must be written as `)`, NEVER as `\\)`. "
                "For example: $(a+b)$ is correct, $(a+b\))$ is WRONG.\n"
                "5. Use standard English as used in HKDSE exam papers.\n"
                "6. Output JSON format with fields: question, options(A/B/C/D), "
                "correct_answer, hkdse_trap, solution."
            )
            # Build examples section if real DSE questions provided
            examples_text = ""
            if examples:
                examples_text = "\n\nREFERENCE: Study these real DSE exam questions for style, difficulty, and format. Your generated questions MUST closely mimic this style:\n"
                for i, ex in enumerate(examples[:3], 1):
                    q_text = ex.get('question', '')[:200]
                    opts = ex.get('options', {})
                    opts_text = ' | '.join(f"{k}: {v[:60]}" for k, v in opts.items() if k in 'ABCD')
                    examples_text += f"\nExample {i}: {q_text}\nOptions: {opts_text}\nCorrect: {ex.get('correct_answer', '')}\n"

            user_prompt = (
                f"Generate {count} DSE-style MCQs for the following topic:\n\n"
                f"Topic code: {knowledge_code}\n"
                f"Topic name: {topic_name}\n"
                f"Core concepts: {', '.join(core_points)}\n"
                f"Target difficulty: {difficulty}\n"
                f"{examples_text}\n"
                "Output format (JSON array):\n"
                "[\n"
                "  {\n"
                '    "question": "Question text (LaTeX wrapped in $)",\n'
                '    "options": {\n'
                '      "A": "Option A text",\n'
                '      "B": "Option B text",\n'
                '      "C": "Option C text",\n'
                '      "D": "Option D text"\n'
                "    },\n"
                '    "correct_answer": "A",\n'
                '    "hkdse_trap": "Trap analysis",\n'
                '    "solution": "Step-by-step solution"\n'
                "  }\n"
                "]"
            )
        else:
            system_prompt = (
                "你係香港考試及評核局（HKEAA）"
                "數學科必修部分試卷二（選擇題）"
                "嘅資深命題專家。\n\n"
                "Task:\n"
                "根據傳入嘅【知識點編碼】同【目標難度】，"
                "生成高仿真嘅 DSE 選擇題。\n\n"
                "Constraints:\n"
                "1. 嚴禁加入故事性、生活情境化描述。"
                "題幹極簡、嚴謹，直接切入數學問題。\n"
                "2. 干擾項（錯誤選項）必須基於典型錯誤設計"
                "（如：判別式漏掉等號、忘記開方、移項漏負號）。\n"
                "3. 所有數學公式使用 LaTeX 格式（行內 $...$，獨立 $$...$$）。\n"
                "4. KaTeX 語法規則（必須嚴格遵守）：\n"
                "   - 分數：$\\\\frac{a}{b}$（JSON 中雙反斜線）\n"
                "   - 上標：$x^{2}$，下標：$a_{1}$\n"
                "   - 根號：$\\\\sqrt{x}$，$\\\\sqrt[3]{x}$\n"
                "   - 希臘字母：$\\\\alpha$, $\\\\beta$, $\\\\theta$, $\\\\pi$\n"
                "   - 運算符：$\\\\times$, $\\\\div$, $\\\\pm$, $\\\\mp$\n"
                "   - 不等號：$\\\\leq$, $\\\\geq$, $\\\\neq$\n"
                "   - 三角函數：$\\\\sin$, $\\\\cos$, $\\\\tan$\n"
                "   - 對數：$\\\\log$, $\\\\ln$\n"
                "   - 絕對值：$|x|$\n"
                "   - 禁止使用 Unicode 數學符號（× ÷ ± ≤ ≥ √），必須用 LaTeX 命令\n"
                "   - 確保括號配對：$\\\\frac{num}{den}$ 不能寫成 $\\\\frac{num}{den$\n"
                "   - 重要：切勿在數學公式中使用 \\\\)。括號 `)` 在 $...$ 中直接寫 `)`，唔好寫成 `\\)`。"
                "例如：$(a+b)$ 正確，$(a+b\))$ 錯誤。\n"
                "5. 使用標準香港中學數學繁體書面語。\n"
                "6. 必須輸出 JSON 格式，包含 question, options(A/B/C/D), "
                "correct_answer, hkdse_trap, solution 字段。"
            )
            # Build examples section if real DSE questions provided
            examples_text = ""
            if examples:
                examples_text = "\n\n參考：請研究以下真實 DSE 考題的風格、難度和格式。你生成的題目必須高度模仿此風格：\n"
                for i, ex in enumerate(examples[:3], 1):
                    q_text = ex.get('question', '')[:200]
                    opts = ex.get('options', {})
                    opts_text = ' | '.join(f"{k}: {v[:60]}" for k, v in opts.items() if k in 'ABCD')
                    examples_text += f"\n範例{i}：{q_text}\n選項：{opts_text}\n正確答案：{ex.get('correct_answer', '')}\n"

            user_prompt = (
                f"請為以下知識點生成 {count} 道 DSE 風格選擇題：\n\n"
                f"知識點編碼：{knowledge_code}\n"
                f"知識點名稱：{topic_name}\n"
                f"核心考核點：{', '.join(core_points)}\n"
                f"目標難度：{difficulty}\n"
                f"{examples_text}\n"
                "輸出格式（JSON 數組）：\n"
                "[\n"
                "  {\n"
                '    "question": "題幹文本（LaTeX用$包裹）",\n'
                '    "options": {\n'
                '      "A": "選項A文本",\n'
                '      "B": "選項B文本",\n'
                '      "C": "選項C文本",\n'
                '      "D": "選項D文本"\n'
                "    },\n"
                '    "correct_answer": "A",\n'
                '    "hkdse_trap": "陷阱分析",\n'
                '    "solution": "詳細步驟解析"\n'
                "  }\n"
                "]"
            )

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.7,
                "max_tokens": 4000,
            }

            resp = requests.post(
                self.api_url, headers=headers, json=payload, timeout=60
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

            # -- extract JSON array from response --
            json_match = re.search(r"```json\s*(.*?)\s*```", content, re.DOTALL)
            if json_match:
                content = json_match.group(1)
            else:
                json_match = re.search(r"\[.*\]", content, re.DOTALL)
                if json_match:
                    content = json_match.group(0)

            questions = json.loads(content)

            # -- validate --
            validated: list[dict] = []
            for q in questions[:count]:
                if all(
                    k in q
                    for k in [
                        "question",
                        "options",
                        "correct_answer",
                        "hkdse_trap",
                        "solution",
                    ]
                ):
                    if all(opt in q["options"] for opt in ["A", "B", "C", "D"]):
                        validated.append(q)

            return validated if validated else None

        except Exception as e:
            print(f"LLM generation failed: {e}")
            return None

    def review_question(
        self,
        question_data: dict,
        lang: str = "zh-HK",
        custom_system_prompt: Optional[str] = None,
    ) -> Optional[dict]:
        """Review a single question for correctness, KaTeX syntax, difficulty, and quality.

        Returns a dict with: is_correct, katex_errors, difficulty, quality_score,
        issues, suggestions, corrected (or None if no fix needed).
        """
        q_text = question_data.get("question", "")
        options = question_data.get("options", {})
        correct = question_data.get("correct_answer", "")
        trap = question_data.get("hkdse_trap", "")
        solution = question_data.get("solution", "")
        kc = question_data.get("knowledge_code", "")

        opts_str = "\n".join(f"  {k}: {v}" for k, v in options.items() if k in "ABCD")

        katex_rules = (
            "- Fractions: $\\frac{a}{b}$\n"
            "- Superscript: $x^{2}$, Subscript: $a_{1}$\n"
            "- Square root: $\\sqrt{x}$, $\\sqrt[3]{x}$\n"
            "- Greek: $\\alpha$, $\\beta$, $\\theta$, $\\pi$\n"
            "- Operators: $\\times$, $\\div$, $\\pm$, $\\mp$\n"
            "- Inequalities: $\\leq$, $\\geq$, $\\neq$\n"
            "- Trig: $\\sin$, $\\cos$, $\\tan$\n"
            "- Log: $\\log$, $\\ln$\n"
            "- Absolute: $|x|$\n"
            "- NEVER use raw Unicode math symbols (× ÷ ± ≤ ≥ √). Always use LaTeX commands.\n"
            "- Ensure all braces are balanced.\n"
            "- WATCH for \\\\): a closing parenthesis in math must be `)`, NEVER `\\)`. "
            "For example, $(a+b)$ is correct, but $(a+b\))$ will CRASH KaTeX."
        )

        # Allow override via editable prompt_settings
        if custom_system_prompt and custom_system_prompt.strip():
            system_prompt = custom_system_prompt
        elif lang == "en":
            system_prompt = (
                "You are a senior DSE Mathematics examiner and question reviewer for HKEAA.\n\n"
                "Your task is to REVIEW the given MCQ for:\n"
                "1. Mathematical correctness — is the question well-formed and solvable?\n"
                "2. Answer correctness — is the marked correct answer actually correct?\n"
                "3. KaTeX syntax — are all math formulas using correct KaTeX/LaTeX syntax?\n"
                "   Rules:\n" + katex_rules + "\n"
                "4. Distractor quality — are wrong options based on plausible student errors?\n"
                "5. Solution completeness — is the solution step-by-step and correct?\n"
                "6. Trap analysis — is the hkdse_trap accurate and helpful?\n"
                "7. Difficulty assessment — MUST rate as one of DSE official four levels (2:3:3:2):\n"
                "   - easy (Level 1, 25-35%): single-step direct substitution/single formula, e.g. f(2)=, |a|=;\n"
                "   - moderate (Level 2a, part of 45-55%): 2 steps, single topic, e.g. completing the square/median;\n"
                "   - demanding (Level 2b, part of 45-55%): 3+ steps or 1 trap/cross-concept, e.g. Vieta+discriminant;\n"
                "   - very_demanding (Level 3, 20-25%): cross-chapter synthesis, construction or double trap;\n"
                "   In a 10-question paper approx 2:3:3:2, 2a+2b total 45-55%.\n\n"
                "Output a JSON object with these fields:\n"
                "{\n"
                '  "is_correct": true/false,\n'
                '  "katex_errors": ["list of KaTeX syntax issues found"],\n'
                '  "difficulty": "easy" | "moderate" | "demanding" | "very_demanding",\n'
                '  "quality_score": 1-10,\n'
                '  "issues": ["list of problems found"],\n'
                '  "suggestions": ["list of improvement suggestions"],\n'
                '  "corrected": {\n'
                '    "question": "corrected question text",\n'
                '    "options": {"A":"","B":"","C":"","D":""},\n'
                '    "correct_answer": "A",\n'
                '    "hkdse_trap": "corrected trap analysis",\n'
                '    "solution": "corrected solution"\n'
                "  }\n"
                "}\n\n"
                "If no corrections are needed, set \"corrected\" to null.\n"
                "If the question is fundamentally correct with only minor KaTeX issues, "
                "still provide the corrected version with fixed syntax.\n"
                "Be strict about KaTeX syntax — every formula must render correctly. Be strict about difficulty — must use four levels."
            )
        else:
            system_prompt = (
                "你係香港考試及評核局（HKEAA）資深DSE數學科審題員。\n\n"
                "你嘅任務係審查以下選擇題：\n"
                "1. 數學正確性 — 題目是否成立、可解？\n"
                "2. 答案正確性 — 標記嘅正確答案是否真係正確？\n"
                "3. KaTeX語法 — 所有數學公式是否使用正確嘅KaTeX/LaTeX語法？\n"
                "   規則：\n" + katex_rules + "\n"
                "4. 干擾項質量 — 錯誤選項是否基於學生常見錯誤？\n"
                "5. 解題步驟 — solution 是否完整、正確？\n"
                "6. 陷阱分析 — hkdse_trap 是否準確、有幫助？\n"
                "7. 難度評估 — 必須嚴格按 DSE官方四档（2:3:3:2）評為其一：\n"
                "   - easy (1 程度浅 25-35%)： 单步直代/单公式，如 f(2)= |a|= 因式分解；\n"
                "   - moderate (2a 程度中-普通)： 2步以内、单一知识点，如配方法/中位數；\n"
                "   - demanding (2b 程度中-偏难)： 3步+1陷阱或跨小概念，如 韦达+判别式、圆心+切线；\n"
                "   - very_demanding (3 程度深 20-25%)： 跨章节综合、需构造或双陷阱；\n"
                "   全卷10题约2:3:3:2，2a+2b合计45-55%。\n\n"
                "輸出 JSON 格式：\n"
                "{\n"
                '  "is_correct": true/false,\n'
                '  "katex_errors": ["KaTeX語法問題列表"],\n'
                '  "difficulty": "easy" | "moderate" | "demanding" | "very_demanding",\n'
                '  "quality_score": 1-10,\n'
                '  "issues": ["發現嘅問題列表"],\n'
                '  "suggestions": ["改進建議列表"],\n'
                '  "corrected": {\n'
                '    "question": "修正後嘅題目",\n'
                '    "options": {"A":"","B":"","C":"","D":""},\n'
                '    "correct_answer": "A",\n'
                '    "hkdse_trap": "修正後嘅陷阱分析",\n'
                '    "solution": "修正後嘅解題步驟"\n'
                "  }\n"
                "}\n\n"
                "如果唔需要修正，\"corrected\" 設為 null。\n"
                "如果題目基本上正確但有少許KaTeX問題，都要提供修正版本。\n"
                "對KaTeX語法要嚴格 — 每個公式必須正確渲染。對難度要嚴格按四档定义。"
            )

        user_prompt = (
            f"Knowledge code: {kc}\n\n"
            f"Question:\n{q_text}\n\n"
            f"Options:\n{opts_str}\n\n"
            f"Correct answer: {correct}\n\n"
            f"Trap analysis:\n{trap}\n\n"
            f"Solution:\n{solution}"
        )

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 4000,
            }
            resp = requests.post(
                self.api_url, headers=headers, json=payload, timeout=60
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

            result = _extract_json(content)
            if not isinstance(result, dict):
                return None

            # Ensure required fields exist with defaults
            result.setdefault("is_correct", True)
            result.setdefault("katex_errors", [])
            result.setdefault("difficulty", "medium")
            result.setdefault("quality_score", 7)
            result.setdefault("issues", [])
            result.setdefault("suggestions", [])
            result.setdefault("corrected", None)

            return result

        except Exception as e:
            print(f"Question review failed: {e}")
            return None

    def detect_duplicates(self, questions: list[dict], lang: str = "zh-HK") -> Optional[list[dict]]:
        """Detect duplicate questions within a batch using LLM.

        Args:
            questions: List of dicts with keys: id, question, options, correct_answer.
            lang: Language for the prompt.

        Returns:
            List of duplicate groups, each with 'question_ids' and 'reason',
            or empty list if no duplicates, or None on failure.
        """
        if len(questions) < 2:
            return []

        # Build a numbered list for the prompt
        q_list = ""
        for i, q in enumerate(questions):
            opts = q.get("options", {})
            if isinstance(opts, dict):
                opts_str = ", ".join(f"{k}: {v}" for k, v in opts.items())
            else:
                opts_str = str(opts)
            q_list += (
                f"\n[#{i + 1}] ID: {q['id']}\n"
                f"題目: {q.get('question', '')}\n"
                f"選項: {opts_str}\n"
                f"答案: {q.get('correct_answer', '')}\n"
            )

        if lang == "en":
            system_prompt = (
                "You are a DSE Mathematics question curator. "
                "Analyze the following questions and identify DUPLICATE groups.\n\n"
                "Two questions are 'duplicates' if they test the SAME mathematical concept "
                "with the SAME solution path, even if the wording or LaTeX formatting differs slightly. "
                "Minor differences like different variable names, cosmetic LaTeX changes, "
                "or rephrased stems that don't change the math do NOT make them different.\n\n"
                "Return JSON: {\"duplicate_groups\": [{\"question_ids\": [\"id1\", \"id2\", ...], "
                "\"reason\": \"brief explanation of why they are duplicates\"}]}\n\n"
                "If no duplicates exist, return {\"duplicate_groups\": []}.\n"
                "Only return JSON, no extra text."
            )
        else:
            system_prompt = (
                "你係資深 DSE 數學科題目管理員。"
                "分析以下題目，找出重複嘅題目組。\n\n"
                "兩道題目如果測試相同嘅數學概念、有相同嘅解題路徑，就算措辭或 LaTeX 格式有少少唔同，都算係重複。"
                "唔同嘅變量名、裝飾性嘅 LaTeX 改動、或者唔改變數學內容嘅改寫，唔算係唔同。\n\n"
                "返回 JSON：{\"duplicate_groups\": [{\"question_ids\": [\"id1\", \"id2\", ...], "
                "\"reason\": \"簡述點解佢哋係重複\"}]}\n\n"
                "如果冇重複題目，返回 {\"duplicate_groups\": []}。\n"
                "只返回 JSON，不要其他文字。"
            )

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": q_list},
                ],
                "temperature": 0.2,
                "max_tokens": 4000,
            }

            resp = requests.post(
                self.api_url, headers=headers, json=payload, timeout=120
            )

            if resp.status_code != 200:
                print(f"detect_duplicates: HTTP {resp.status_code}: {resp.text[:300]}")
                return None

            data = resp.json()
            if "choices" not in data or not data["choices"]:
                return None

            content = data["choices"][0].get("message", {}).get("content", "")
            if not content.strip():
                content = data["choices"][0].get("message", {}).get("reasoning_content", "")
            if not content.strip():
                return None

            result = _extract_json(content)
            groups = result.get("duplicate_groups", [])

            # Validate: each group must have at least 2 IDs
            valid_groups = [g for g in groups if len(g.get("question_ids", [])) >= 2]
            return valid_groups

        except Exception as e:
            print(f"detect_duplicates failed: {e}")
            return None

    def check_topic_match(self, questions: list[dict], topics: list[dict], lang: str = "zh-HK") -> Optional[list[dict]]:
        """Check if questions match their tagged knowledge_code topics.

        Args:
            questions: List of dicts with keys: id, question, options, correct_answer, knowledge_code.
            topics: List of topic dicts from knowledge graph (code, name, name_en, core_points).
            lang: Language for the prompt.

        Returns:
            List of result dicts, each with: id, match (bool), current_code, suggested_code, reason.
            Or None on failure.
        """
        if not questions:
            return []

        # Build topic reference
        topic_ref = "\n".join(
            f"  {t['code']}: {t['name']} ({t['name_en']}) — 核心知識點: {', '.join(t['core_points'])}"
            for t in topics
        )

        # Build question list
        q_list = ""
        for i, q in enumerate(questions):
            opts = q.get("options", {})
            if isinstance(opts, dict):
                opts_str = ", ".join(f"{k}: {v}" for k, v in opts.items())
            else:
                opts_str = str(opts)
            q_list += (
                f"\n[#{i + 1}] ID: {q['id']}\n"
                f"題目: {q.get('question', '')}\n"
                f"選項: {opts_str}\n"
                f"答案: {q.get('correct_answer', '')}\n"
                f"當前標籤: {q.get('knowledge_code', '')}\n"
            )

        if lang == "en":
            system_prompt = (
                "You are a senior DSE Mathematics curriculum expert.\n\n"
                "For each question below, determine if its tagged knowledge topic is CORRECT.\n\n"
                "Available topics:\n" + topic_ref + "\n\n"
                "For each question, check:\n"
                "1. What mathematical concept does the question actually test?\n"
                "2. Does the tagged knowledge_code match the actual content?\n"
                "3. If mismatched, suggest the correct code from the list above.\n\n"
                "Return JSON: {\"results\": [{\"id\": \"...\", \"match\": true/false, "
                "\"current_code\": \"...\", \"suggested_code\": \"... or null if match\", "
                "\"reason\": \"brief explanation\"}]}\n\n"
                "Only return JSON, no extra text."
            )
        else:
            system_prompt = (
                "你係資深 DSE 數學科課程專家。\n\n"
                "逐題檢查以下題目嘅知識點標籤（knowledge_code）是否正確。\n\n"
                "可用知識點列表：\n" + topic_ref + "\n\n"
                "逐題檢查：\n"
                "1. 題目實際考查嘅係咩數學概念？\n"
                "2. 標籤嘅 knowledge_code 同實際內容是否匹配？\n"
                "3. 如果唔匹配，從上面嘅列表中建議正確嘅 code。\n\n"
                "返回 JSON：{\"results\": [{\"id\": \"...\", \"match\": true/false, "
                "\"current_code\": \"...\", \"suggested_code\": \"... 或 null 如果匹配\", "
                "\"reason\": \"簡述原因\"}]}\n\n"
                "只返回 JSON，不要其他文字。"
            )

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": q_list},
                ],
                "temperature": 0.2,
                "max_tokens": 4096,
            }

            resp = requests.post(self.api_url, headers=headers, json=payload, timeout=120)
            resp.raise_for_status()

            data = resp.json()
            if "choices" not in data or not data["choices"]:
                return None

            content = data["choices"][0].get("message", {}).get("content", "")
            if not content.strip():
                content = data["choices"][0].get("message", {}).get("reasoning_content", "")
            if not content.strip():
                return None

            result = _extract_json(content)
            return result.get("results", [])

        except Exception as e:
            print(f"check_topic_match failed: {e}")
            return None

    def _extract_figures(self, image_paths: list[str], figures: list, upload_folder: str) -> list[str]:
        """Crop individual figures from page images using bounding boxes from LLM.

        Args:
            image_paths: Original page image file paths.
            figures: List of {image_index, bbox: [x1,y1,x2,y2], description}.
                     Coordinates are normalized 0-1000 range.
            upload_folder: Directory to save cropped figure images.

        Returns:
            List of cropped figure filenames.
        """
        if not figures:
            return []

        cropped = []
        try:
            from PIL import Image
        except ImportError:
            print("Pillow not installed, cannot crop figures")
            return []

        for fig in figures:
            idx = fig.get("image_index", 0)
            bbox = fig.get("bbox")
            if not bbox or len(bbox) != 4:
                continue
            if idx < 0 or idx >= len(image_paths):
                continue

            path = image_paths[idx]
            if not os.path.exists(path):
                continue

            try:
                img = Image.open(path)
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")

                # Convert normalized coordinates (0-1000) to pixels
                x1 = max(0, int(bbox[0] / 1000 * img.width))
                y1 = max(0, int(bbox[1] / 1000 * img.height))
                x2 = min(img.width, int(bbox[2] / 1000 * img.width))
                y2 = min(img.height, int(bbox[3] / 1000 * img.height))

                # Validate bbox
                if x2 - x1 < 20 or y2 - y1 < 20:
                    continue

                cropped_img = img.crop((x1, y1, x2, y2))
                fname = f"fig_{uuid.uuid4().hex}.jpg"
                cropped_img.save(os.path.join(upload_folder, fname), "JPEG", quality=90)
                cropped.append(fname)
                print(f"Extracted figure: {fname} ({x2-x1}x{y2-y1})")
            except Exception as e:
                print(f"Failed to crop figure from {path}: {e}")
                continue

        return cropped

    def _resize_image(self, image_path: str, max_width: int = 1200, quality: int = 85) -> bytes:
        """Resize and compress an image, returning optimized PNG/JPEG bytes."""
        try:
            from PIL import Image
            img = Image.open(image_path)
            # Convert RGBA to RGB if needed
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            # Resize if too wide
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.LANCZOS)
            import io
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            return buf.getvalue()
        except ImportError:
            # Pillow not installed, read file directly
            with open(image_path, "rb") as f:
                return f.read()

    def parse_question_from_image(
        self,
        image_paths: list[str],
        lang: str = "zh-HK",
        upload_folder: str = "",
        custom_system_prompt: Optional[str] = None,
    ) -> tuple[Optional[dict], str, str]:
        """Parse a DSE question from images using multimodal LLM.

        Returns (result_dict, error_msg, raw_llm_content). On success error_msg is "".
        On failure result_dict is None and error_msg describes the issue.
        """

        # Allow caller to override the entire system prompt (editable via UI)
        if custom_system_prompt and custom_system_prompt.strip():
            system_prompt = custom_system_prompt
        else:
            knowledge_codes_desc = (
                "A-01 (多項式與因式定理), A-02 (一元二次方程), "
                "A-03 (等差與等比數列), A-04 (指數與對數), "
                "G-01 (直線方程), G-02 (圓的方程與性質), "
                "G-03 (三角比與三角恆等式), G-04 (坐標幾何中的距離與中點), "
                "S-01 (統計圖表與數據整理), S-02 (集中趨勢量數), "
                "S-03 (離差量數與標準差), P-01 (概率基礎), "
                "V-01 (向量), M-01 (立體圖形的體積與表面面積)"
            )

            if lang == "en":
                system_prompt = (
                    "You are a senior DSE Mathematics examiner. "
                    "Analyze the uploaded image(s) of DSE math questions.\n\n"
                    "CRITICAL: The image(s) may contain MULTIPLE questions. "
                    "You MUST extract EVERY question visible and return them ALL in a 'questions' array. "
                    "Do NOT return only the first question.\n\n"
                    "Each question in the array has these fields:\n"
                    "- question_number: e.g. 'Q1', 'Q2', 'Q3' (identify from the image)\n"
                    "- question: full question text (LaTeX in $...$)\n"
                    "- options: {A, B, C, D}\n"
                    "- correct_answer: the correct letter\n"
                    "- hkdse_trap: common mistakes analysis\n"
                    "- solution: step-by-step solution\n"
                    "- knowledge_code: one of these codes: " + knowledge_codes_desc + "\n"
                    "- exam_year: Look CAREFULLY for year indicators in the document title, header, or page header. "
                    "Common patterns: '2023 DSE', 'HKDSE 2022', '2020年中學文憑試', 'Sample Paper 2023', etc. "
                    "Apply the year found in the header to ALL questions. Return as 'YYYY', or '' if no year found.\n"
                    "- figures: array of figures (geometric shapes, charts, diagrams) that THIS question references. "
                    "Each figure: {image_index, bbox: [x1,y1,x2,y2], description}. "
                    "Coordinates normalized 0-1000. Empty array [] if no figures.\n\n"
                    "In the question text, use [Figure N] placeholders for figures. "
                    "Do NOT embed full page images.\n\n"
                    "Example for 3 questions: {\"questions\": [{\"question_number\":\"Q1\", ...}, {\"question_number\":\"Q2\", ...}, {\"question_number\":\"Q3\", ...}]}\n\n"
                    "Return ONLY JSON, no extra text."
                )
            else:
                system_prompt = (
                    "你係資深 DSE 數學科考官。"
                    "請分析上傳嘅 DSE 數學題目圖片。\n\n"
                    "重要：圖片中可能包含多道題目。"
                    "你必須提取圖片中可見嘅每一道題目，將佢哋全部放入 'questions' 數組中返回。"
                    "唔好只返回第一道題目！\n\n"
                    "每道題目包含以下字段：\n"
                    "- question_number: 例如 'Q1'、'Q2'、'Q3'（從圖片中識別）\n"
                    "- question: 完整題目文本（LaTeX 用 $...$）\n"
                    "- options: {A, B, C, D}\n"
                    "- correct_answer: 正確答案字母\n"
                    "- hkdse_trap: 常見錯誤陷阱分析\n"
                    "- solution: 詳細解題步驟\n"
                    "- knowledge_code: 以下編碼之一: " + knowledge_codes_desc + "\n"
                    "- exam_year: 仔細查找文件標題、頁眉或頁面頂部嘅年份信息。"
                    "常見格式：'2023 DSE'、'HKDSE 2022'、'2020年中學文憑試'、'Sample Paper 2023' 等。"
                    "將頁眉中搵到嘅年份應用於所有題目。返回 'YYYY'，搵唔到先留空。\n"
                    "- figures: 呢道題目引用嘅圖形（幾何圖形、圖表、示意圖）。"
                    "每個圖形：{image_index, bbox: [x1,y1,x2,y2], description}。"
                    "坐標正規化 0-1000。冇圖形就返回空數組 []。\n\n"
                    "題目文本中，用 [圖1] 等佔位符代替圖形位置。唔好嵌入成頁圖片。\n\n"
                    "範例（3道題目）：{\"questions\": [{\"question_number\":\"Q1\", ...}, {\"question_number\":\"Q2\", ...}, {\"question_number\":\"Q3\", ...}]}\n\n"
                    "只返回 JSON，不要其他文字。"
                )

        # Build multimodal content with base64 images (resized)
        content_parts = [
            {
                "type": "text",
                "text": (
                    "Please analyze the following DSE math question image(s). "
                    "IMPORTANT: Extract ALL questions visible in the image(s), not just the first one. "
                    "If there are multiple questions (e.g., Q1, Q2, Q3...), include ALL of them in the 'questions' array. "
                    "For each question that references a figure/chart/diagram, include the figure's bounding box in the 'figures' field."
                ),
            }
        ]
        total_b64_bytes = 0
        MAX_TOTAL_BYTES = 10 * 1024 * 1024  # 10 MB total for all images

        for path in image_paths:
            try:
                img_bytes = self._resize_image(path)
                # Skip if adding this image exceeds limit
                if total_b64_bytes + len(img_bytes) > MAX_TOTAL_BYTES:
                    print(f"Skipping {path}: total size limit reached")
                    continue
                b64 = base64.b64encode(img_bytes).decode("utf-8")
                total_b64_bytes += len(b64)
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    }
                )
            except FileNotFoundError:
                continue

        if len(content_parts) < 2:
            print("No valid images found for parsing")
            return None, "找不到有效的圖片文件", ""

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content_parts},
                ],
                "temperature": 0.3,
                "max_tokens": 8000,
            }

            resp = requests.post(
                self.api_url, headers=headers, json=payload, timeout=120
            )

            # Check for API errors and provide detailed messages
            if resp.status_code == 400:
                try:
                    err_body = resp.json()
                    err_msg = err_body.get("error", {}).get("message", resp.text[:500])
                except Exception:
                    err_msg = resp.text[:500]
                print(f"API 400 error: {err_msg}")
                return None, f"API 請求失敗 (400)：模型可能不支援圖片輸入。詳情：{err_msg[:200]}", ""

            if resp.status_code == 401:
                print("API 401 error: invalid API key")
                return None, "API Key 無效或已過期，請在設置中更新", ""

            if resp.status_code == 404:
                try:
                    err_body = resp.json()
                    err_msg = err_body.get("error", {}).get("message", resp.text[:500])
                except Exception:
                    err_msg = resp.text[:200]
                print(f"API 404 error: {err_msg}")
                return None, (
                    f"API 返回 404：當前模型不支援圖片輸入，"
                    f"請在設置中更換支援 Vision 的模型（如 openai/gpt-4o、google/gemini-2.0-flash-001）。詳情：{err_msg[:200]}"
                ), ""

            if resp.status_code == 429:
                print("API 429 error: rate limited")
                return None, "API 請求過於頻繁，請稍後重試", ""

            resp.raise_for_status()
            data = resp.json()

            if "choices" not in data or not data["choices"]:
                print(f"API response missing 'choices': {json.dumps(data)[:500]}")
                return None, "API 返回格式異常，請檢查模型名稱是否正確", ""

            content = data["choices"][0]["message"]["content"]
            if not content or not content.strip():
                return None, "AI 返回了空內容，請重試", ""

            try:
                result = _extract_json(content)
            except ValueError:
                return None, f"AI 返回的內容中未找到有效 JSON，請重試（內容前 200 字: {content[:200]}）", content

            # Normalize: support both {"questions": [...]} and single question {...}
            if "questions" in result and isinstance(result["questions"], list):
                questions = result["questions"]
            elif "question" in result:
                # Single question returned (backward compatible)
                questions = [result]
            else:
                return None, "AI 返回的 JSON 中既無 'questions' 數組也無 'question' 字段", content

            if not questions:
                return None, "AI 未提取到任何題目", content

            print(f"[parse_question_from_image] LLM returned {len(questions)} question(s)")

            # Validate and process each question
            required = ["question", "options", "correct_answer", "hkdse_trap", "solution"]
            valid_questions = []
            for i, q in enumerate(questions):
                if not all(k in q for k in required):
                    missing = set(required) - set(q.keys())
                    print(f"Question {i}: missing fields: {missing}, keys: {list(q.keys())}")
                    continue

                # Extract figures for this question
                figures = q.pop("figures", [])
                has_figures = bool(figures)
                if figures and upload_folder:
                    cropped_fnames = self._extract_figures(image_paths, figures, upload_folder)
                    if cropped_fnames:
                        q["_cropped_figures"] = cropped_fnames
                        print(f"Question {i}: extracted {len(cropped_fnames)} figures")
                    else:
                        print(f"Question {i}: figures returned but crop failed")
                print(f"Question {i}: question_number={q.get('question_number','')}, has_figures={has_figures}")

                valid_questions.append(q)

            print(f"[parse_question_from_image] {len(valid_questions)} valid question(s) after validation")
            if not valid_questions:
                return None, "AI 解析結果中無有效題目", content

            return {"questions": valid_questions}, "", content

        except requests.exceptions.Timeout:
            print("API request timed out (120s)")
            return None, "API 請求超時（120秒），請稍後重試", ""
        except requests.exceptions.ConnectionError as e:
            print(f"API connection error: {e}")
            return None, f"無法連接 API ({self.api_url})，請檢查網絡或 API 地址", ""
        except Exception as e:
            print(f"Image parsing failed: {type(e).__name__}: {e}")
            return None, f"解析失敗: {type(e).__name__}: {str(e)[:200]}", ""

    def identify_figures_in_pages(
        self,
        image_paths: list[str],
        question_text: str,
        lang: str = "zh-HK",
        upload_folder: str = "",
    ) -> list[str]:
        """Use vision model to identify and crop figures from page images.

        After MinerU extracts question text from pages, this method sends the
        original page images to the vision model with the question context,
        asking it to identify referenced figures and return bounding boxes.
        Then crops those figures from the original images.

        Args:
            image_paths: Original page image file paths.
            question_text: The extracted question text (for context).
            lang: Language for prompts.
            upload_folder: Directory to save cropped figures.

        Returns:
            List of cropped figure filenames, or empty list if none found.
        """
        if not image_paths or not upload_folder:
            return []

        try:
            from PIL import Image
        except ImportError:
            print("Pillow not installed, cannot crop figures")
            return []

        if lang == "en":
            prompt = (
                "The following is a DSE math question extracted from a document.\n\n"
                f"Question: {question_text[:2000]}\n\n"
                "Look at the page image(s) below. Identify ONLY the figures (geometric shapes, "
                "charts, diagrams) that this question references. Do NOT return full page images.\n\n"
                "Return a JSON object with a 'figures' array. Each figure: "
                "{image_index, bbox: [x1,y1,x2,y2], description}. "
                "Coordinates normalized 0-1000. If no figures, return {\"figures\": []}.\n\n"
                "Return ONLY JSON, no extra text."
            )
        else:
            prompt = (
                "以下係從文件中提取嘅 DSE 數學題目。\n\n"
                f"題目：{question_text[:2000]}\n\n"
                "請睇下面嘅頁面圖片。只識別呢道題目引用嘅圖形（幾何圖形、圖表、示意圖）。"
                "唔好返回成頁圖片。\n\n"
                "返回一個 JSON 對象，包含 'figures' 數組。每個圖形："
                "{image_index, bbox: [x1,y1,x2,y2], description}。"
                "坐標正規化 0-1000。冇圖形就返回 {\"figures\": []}。\n\n"
                "只返回 JSON，不要其他文字。"
            )

        content_parts = [{"type": "text", "text": prompt}]
        total_b64_bytes = 0
        MAX_TOTAL_BYTES = 10 * 1024 * 1024

        for path in image_paths:
            try:
                img_bytes = self._resize_image(path)
                if total_b64_bytes + len(img_bytes) > MAX_TOTAL_BYTES:
                    continue
                b64 = base64.b64encode(img_bytes).decode("utf-8")
                total_b64_bytes += len(b64)
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                })
            except FileNotFoundError:
                continue

        if len(content_parts) < 2:
            return []

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "user", "content": content_parts},
                ],
                "temperature": 0.2,
                "max_tokens": 2000,
            }

            resp = requests.post(self.api_url, headers=headers, json=payload, timeout=120)
            if resp.status_code != 200:
                print(f"Figure identification failed: HTTP {resp.status_code}")
                return []

            data = resp.json()
            if "choices" not in data or not data["choices"]:
                return []

            content = data["choices"][0]["message"]["content"]
            if not content or not content.strip():
                return []

            result = _extract_json(content)
            figures = result.get("figures", [])
            if not figures:
                return []

            return self._extract_figures(image_paths, figures, upload_folder)

        except Exception as e:
            print(f"Figure identification failed: {type(e).__name__}: {e}")
            return []

    @staticmethod
    def _split_markdown_by_questions(markdown: str) -> list[str]:
        """Split markdown into chunks by question boundaries.

        Looks for patterns like Q1, Q2, Question 1, 第1題, 1., 1．, 2., etc.
        Handles both ASCII period (.) and full-width period (．), with or without
        trailing whitespace. Falls back to splitting by page breaks (---) if no
        question markers found. Each chunk is limited to ~4000 chars.
        """
        import re

        CHUNK_LIMIT = 2500

        # Question number patterns:
        #   Q1, Q 1, Q12, Q 12
        #   Question 1, Question 12
        #   第1題, 第12題
        #   1. (ASCII period, optional whitespace before content)
        #   1．(full-width period)
        # Lookahead requires start-of-line or newline before the number
        q_pattern = (
            r'\n(?=Q\s*\d{1,2}\b'
            r'|Question\s+\d{1,2}\b'
            r'|第\s*\d{1,2}\s*題'
            r'|\d{1,2}[.．]\s*)'
        )
        parts = re.split(q_pattern, markdown, flags=re.IGNORECASE)

        if len(parts) > 1:
            # Filter out empty/whitespace-only parts
            filtered = [p.strip() for p in parts if p.strip()]

            # Merge header (first part without question markers) into the first question
            if len(filtered) >= 2:
                first = filtered[0]
                has_question = bool(re.search(
                    r'(?:Q\s*\d|Question\s+\d|第\s*\d\s*題|\d{1,2}[.．])',
                    first, re.IGNORECASE
                ))
                if not has_question:
                    filtered[1] = first + "\n\n" + filtered[1]
                    filtered = filtered[1:]

            chunks = filtered
        else:
            # No question markers found — split by page breaks (---)
            parts = markdown.split('\n---\n')
            if len(parts) <= 1:
                parts = markdown.split('\n\n---\n\n')
            if len(parts) <= 1:
                chunks = []
                for i in range(0, len(markdown), CHUNK_LIMIT):
                    chunk = markdown[i:i + CHUNK_LIMIT].strip()
                    if chunk:
                        chunks.append(chunk)
            else:
                chunks = [p.strip() for p in parts if p.strip()]

        # Enforce size limit: split oversized chunks by page breaks or character limit
        sized = []
        for chunk in chunks:
            if len(chunk) <= CHUNK_LIMIT:
                sized.append(chunk)
            else:
                # Try splitting by page breaks first
                sub_parts = chunk.split('\n---\n')
                if len(sub_parts) <= 1:
                    sub_parts = chunk.split('\n\n---\n\n')
                if len(sub_parts) > 1:
                    for sp in sub_parts:
                        sp = sp.strip()
                        if not sp:
                            continue
                        if len(sp) <= CHUNK_LIMIT:
                            sized.append(sp)
                        else:
                            for i in range(0, len(sp), CHUNK_LIMIT):
                                sub = sp[i:i + CHUNK_LIMIT].strip()
                                if sub:
                                    sized.append(sub)
                else:
                    for i in range(0, len(chunk), CHUNK_LIMIT):
                        sub = chunk[i:i + CHUNK_LIMIT].strip()
                        if sub:
                            sized.append(sub)

        # Merge consecutive small chunks to reduce LLM API calls
        # (39 single-question chunks → ~10 multi-question chunks)
        merged = []
        buf = ""
        for chunk in sized:
            if buf and len(buf) + len(chunk) + 2 > CHUNK_LIMIT:
                merged.append(buf)
                buf = chunk
            else:
                buf = (buf + "\n\n" + chunk).strip() if buf else chunk
        if buf:
            merged.append(buf)

        return merged if merged else [markdown[:CHUNK_LIMIT]]

    def parse_question_from_markdown(
        self,
        markdown: str,
        lang: str = "zh-HK",
        custom_system_prompt: Optional[str] = None,
    ):
        """Extract structured question JSON from MinerU markdown output.

        Generator that yields progress strings during processing, then yields
        the final result tuple (result_dict, error_msg, combined_raw_llm).

        Callers should iterate: for item in gen: if isinstance(item, str): progress
        else: result, error, raw = item
        """

        if custom_system_prompt and custom_system_prompt.strip():
            system_prompt = custom_system_prompt
        else:
            knowledge_codes_desc = (
                "A-01 (多項式與因式定理), A-02 (一元二次方程), "
                "A-03 (等差與等比數列), A-04 (指數與對數), "
                "G-01 (直線方程), G-02 (圓的方程與性質), "
                "G-03 (三角比與三角恆等式), G-04 (坐標幾何中的距離與中點), "
                "S-01 (統計圖表與數據整理), S-02 (集中趨勢量數), "
                "S-03 (離差量數與標準差), P-01 (概率基礎), "
                "V-01 (向量), M-01 (立體圖形的體積與表面面積)"
            )

            if lang == "en":
                system_prompt = (
                    "You are a senior DSE Mathematics examiner. "
                    "The following is OCR-extracted text from DSE math question(s).\n\n"
                    "CRITICAL: The text may contain MULTIPLE questions. "
                    "You MUST extract EVERY question and return them ALL in a 'questions' array. "
                    "Do NOT return only the first question.\n\n"
                    "Each question in the array has these fields:\n"
                    "- question_number: e.g. 'Q1', 'Q2', 'Q3' (identify from the text)\n"
                    "- question: The QUESTION STEM ONLY (LaTeX in $...$). "
                    "Do NOT include option text (A/B/C/D) in this field — options go in the options field.\n"
                    "- options: {A, B, C, D} — each option as a separate string\n"
                    "- correct_answer: the correct letter (infer if not explicit)\n"
                    "- hkdse_trap: common mistakes analysis\n"
                    "- solution: step-by-step solution\n"
                    "- knowledge_code: one of these codes: " + knowledge_codes_desc + "\n"
                    "- exam_year: Look CAREFULLY for year indicators in the document title, header, or filename. "
                    "Common patterns: '2023 DSE', 'HKDSE 2022', 'DSE Mathematics 2021', '2020年中學文憑試', "
                    "'2019-CE', 'Sample Paper 2023', etc. If the document header shows a year, apply it to ALL questions. "
                    "If individual questions have year markers, use those. Return as 'YYYY' string, or '' if truly no year found.\n\n"
                    "Do NOT insert any image references or placeholders. "
                    "If the text contains image tags like <!-- image--> or ![](file), REMOVE them entirely.\n\n"
                    "CRITICAL KaTeX syntax rules:\n"
                    "- Fractions: $\\\\frac{a}{b}$ (double backslash in JSON string)\n"
                    "- Superscript: $x^{2}$, Subscript: $a_{1}$\n"
                    "- Square root: $\\\\sqrt{x}$\n"
                    "- Greek: $\\\\alpha$, $\\\\beta$, $\\\\theta$, $\\\\pi$\n"
                    "- Operators: $\\\\times$, $\\\\div$, $\\\\pm$\n"
                    "- Inequalities: $\\\\leq$, $\\\\geq$, $\\\\neq$\n"
                    "- Trig: $\\\\sin$, $\\\\cos$, $\\\\tan$\n"
                    "- NEVER use raw Unicode math symbols (× ÷ ± ≤ ≥ √). Always use LaTeX commands.\n"
                    "- Ensure all braces are balanced.\n"
                    "- CRITICAL: Never use \\\\) inside math. "
                    "Write `)` directly inside $...$, not `\\)`. "
                    "E.g., $(a+b)$ is correct, $(a+b\))$ is WRONG.\n\n"
                    "Example: {\"questions\": [{\"question_number\":\"Q1\", \"question\":\"Solve $x^2=4$.\", \"options\":{\"A\":\"$2$\",\"B\":\"$-2$\",\"C\":\"$\\\\pm 2$\",\"D\":\"$4$\"}, ...}]}\n\n"
                    "Return ONLY JSON, no extra text."
                )
            else:
                system_prompt = (
                    "你係資深 DSE 數學科考官。"
                    "以下係由 OCR 提取嘅 DSE 數學題目文本。\n\n"
                    "重要：文本中可能包含多道題目。"
                    "你必須提取每一道題目，將佢哋全部放入 'questions' 數組中返回。"
                    "唔好只返回第一道題目！\n\n"
                    "每道題目包含以下字段：\n"
                    "- question_number: 例如 'Q1'、'Q2'、'Q3'（從文本中識別）\n"
                    "- question: 只放題目主幹文本（LaTeX 用 $...$）。"
                    "唔好將選項內容（A/B/C/D）放入呢個字段，選項放喺 options 字段。\n"
                    "- options: {A, B, C, D} — 每個選項獨立字符串\n"
                    "- correct_answer: 正確答案字母（如無明確答案，請根據題目推斷）\n"
                    "- hkdse_trap: 常見錯誤陷阱分析\n"
                    "- solution: 詳細解題步驟\n"
                    "- knowledge_code: 以下編碼之一: " + knowledge_codes_desc + "\n"
                    "- exam_year: 仔細查找文件標題、頁眉或文件名中的年份信息。"
                    "常見格式：'2023 DSE'、'HKDSE 2022'、'DSE Mathematics 2021'、'2020年中學文憑試'、"
                    "'2019-CE'、'Sample Paper 2023' 等。如果文件標題有年份，應用於所有題目。"
                    "如個別題目有年份標記，用該題目的。返回 'YYYY' 字符串，確實找不到才留空。\n\n"
                    "唔好插入任何圖片引用或佔位符。"
                    "如果文本中有 <!-- image--> 或 ![](file) 等圖片標記，直接刪除。\n\n"
                    "KaTeX 語法規則（必須嚴格遵守）：\n"
                    "- 分數：$\\\\frac{a}{b}$（JSON 中雙反斜線）\n"
                    "- 上標：$x^{2}$，下標：$a_{1}$\n"
                    "- 根號：$\\\\sqrt{x}$\n"
                    "- 希臘字母：$\\\\alpha$, $\\\\beta$, $\\\\theta$, $\\\\pi$\n"
                    "- 運算符：$\\\\times$, $\\\\div$, $\\\\pm$\n"
                    "- 不等號：$\\\\leq$, $\\\\geq$, $\\\\neq$\n"
                    "- 三角函數：$\\\\sin$, $\\\\cos$, $\\\\tan$\n"
                    "- 禁止使用 Unicode 數學符號（× ÷ ± ≤ ≥ √），必須用 LaTeX 命令\n"
                    "- 確保括號配對\n"
                    "- 重要：切勿在數學公式中使用 \\\\)。括號 `)` 喺 $...$ 入面直接寫 `)`，唔好寫成 `\\)`。"
                    "例如：$(a+b)$ 正確，$(a+b\))$ 錯誤。\n\n"
                    "範例：{\"questions\": [{\"question_number\":\"Q1\", \"question\":\"解方程 $x^2=4$。\", \"options\":{\"A\":\"$2$\",\"B\":\"$-2$\",\"C\":\"$\\\\pm 2$\",\"D\":\"$4$\"}, ...}]}\n\n"
                    "只返回 JSON，不要其他文字。"
                )

        # Compress LaTeX whitespace to reduce token usage
        # e.g. "${ \frac { x } { y } }$" → "${\frac{x}{y}}$"
        def _compress_latex(text):
            import re as _re
            def _compress_match(m):
                return m.group(0).replace(' ', '')
            # Match $...$ and $$...$$ (non-greedy)
            return _re.sub(r'\$\$[^$]+?\$\$|\$[^$]+?\$', _compress_match, text)

        markdown = _compress_latex(markdown)

        # Extract year from document header before splitting
        detected_year = ""
        year_patterns = [
            r'(?:HK)?DSE\s*(?:Math(?:ematics)?(?:\s*Paper)?\s*)?(\d{4})',
            r'(\d{4})\s*(?:年|DSE|HKDSE|CE|文憑試)',
            r'(?:Sample\s*Paper|Past\s*Paper|真題)\s*(\d{4})',
            r'(\d{4})[-–](\d{4})\s*(?:DSE|HKDSE|CE)',
        ]
        for pat in year_patterns:
            m = re.search(pat, markdown[:2000], re.IGNORECASE)
            if m:
                # For range patterns like "2022-2023", take the second year
                detected_year = m.group(2) if m.lastindex and m.lastindex >= 2 and m.group(2) else m.group(1)
                print(f"[parse_question_from_markdown] Detected year from header: {detected_year}")
                break

        year_context = ""
        if detected_year:
            year_context = f"\n\nIMPORTANT: The document header indicates this is from year {detected_year}. Set exam_year to '{detected_year}' for ALL questions unless a question has a different explicit year."

        # Split markdown into chunks by question boundaries for large documents
        chunks = self._split_markdown_by_questions(markdown)
        print(f"[parse_question_from_markdown] Split {len(markdown)} chars into {len(chunks)} chunk(s)")

        all_valid_questions = []
        all_raw_responses = []
        errors = []

        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }

            for chunk_idx, chunk in enumerate(chunks):
                print(f"[parse_question_from_markdown] Chunk {chunk_idx + 1}/{len(chunks)}: {len(chunk)} chars, first 200: {chunk[:200]!r}")

                user_content = chunk + year_context if year_context else chunk
                payload = {
                    "model": self.model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 16000,
                }

                resp = None
                _last_status = 0
                for _attempt in range(4):  # 1 initial + 3 retries
                    try:
                        resp = requests.post(
                            self.api_url, headers=headers, json=payload, timeout=120
                        )
                    except requests.exceptions.Timeout:
                        if _attempt < 3:
                            time.sleep(2 ** _attempt)
                            continue
                        errors.append(f"Chunk {chunk_idx + 1}: timeout")
                        break
                    except requests.exceptions.ConnectionError as e:
                        yield (None, f"無法連接 API ({self.api_url}): {e}", "")
                        return

                    if resp.status_code == 401:
                        yield (None, "API Key 無效或已過期，請在設置中更新", "")
                        return

                    _last_status = resp.status_code
                    if resp.status_code == 200:
                        break  # success

                    if resp.status_code in (429, 500, 502, 503, 504) and _attempt < 3:
                        import time; time.sleep(2 ** _attempt)
                        continue

                    # Non-retryable or exhausted retries
                    errors.append(f"Chunk {chunk_idx + 1}: HTTP {resp.status_code}")
                    break

                if _last_status != 200:
                    continue

                data = resp.json()
                if "choices" not in data or not data["choices"]:
                    print(f"Chunk {chunk_idx + 1}: API response missing 'choices': {json.dumps(data, ensure_ascii=False)[:300]}")
                    errors.append(f"Chunk {chunk_idx + 1}: API 返回格式異常")
                    continue

                choice = data["choices"][0]
                msg = choice.get("message", {})
                finish_reason = choice.get("finish_reason", "")
                result_text = msg.get("content") or ""
                # Some models (DeepSeek/QwQ) put output in reasoning_content
                if not result_text.strip() and msg.get("reasoning_content"):
                    result_text = msg["reasoning_content"]
                if not result_text or not result_text.strip():
                    print(f"Chunk {chunk_idx + 1}: Empty content. finish_reason={finish_reason}, msg keys={list(msg.keys())}")
                    # One retry for empty content
                    time.sleep(2)
                    try:
                        resp2 = requests.post(self.api_url, headers=headers, json=payload, timeout=120)
                        if resp2.status_code == 200:
                            d2 = resp2.json()
                            if d2.get("choices"):
                                m2 = d2["choices"][0].get("message", {})
                                result_text = m2.get("content") or ""
                                if not result_text.strip() and m2.get("reasoning_content"):
                                    result_text = m2["reasoning_content"]
                                if not result_text.strip():
                                    print(f"Chunk {chunk_idx + 1}: Still empty after retry. Response: {json.dumps(d2, ensure_ascii=False)[:500]}")
                    except Exception as _retry_err:
                        print(f"Chunk {chunk_idx + 1}: Retry failed: {_retry_err}")
                    if not result_text or not result_text.strip():
                        err_detail = f"finish_reason={finish_reason}" if finish_reason else ""
                        errors.append(f"Chunk {chunk_idx + 1}: AI 返回空內容 ({err_detail})")
                        continue

                all_raw_responses.append(result_text)

                try:
                    result = _extract_json(result_text)
                except ValueError:
                    if finish_reason == "length":
                        err_msg = f"Chunk {chunk_idx + 1}: 輸出被截斷 (finish_reason=length)，題目過多，請減少上傳數量重試"
                        print(f"Chunk {chunk_idx + 1}: TRUNCATED (finish_reason=length). Response length: {len(result_text)} chars")
                    else:
                        err_msg = f"Chunk {chunk_idx + 1}: 無效 JSON (finish_reason={finish_reason})"
                        print(f"Chunk {chunk_idx + 1}: Invalid JSON (finish_reason={finish_reason}, first 300 chars: {result_text[:300]})")
                    errors.append(err_msg)
                    continue

                # Normalize: support {"questions": [...]}, single {...}, or raw [...]
                if isinstance(result, list):
                    questions = result
                elif "questions" in result and isinstance(result["questions"], list):
                    questions = result["questions"]
                elif "question" in result:
                    questions = [result]
                else:
                    print(f"Chunk {chunk_idx + 1}: No 'questions' or 'question' field")
                    continue

                # Validate each question
                required = ["question", "options", "correct_answer", "hkdse_trap", "solution"]
                for i, q in enumerate(questions):
                    if not all(k in q for k in required):
                        missing = set(required) - set(q.keys())
                        print(f"Chunk {chunk_idx + 1} Q{i}: missing fields: {missing}")
                        continue
                    all_valid_questions.append(q)

                yield f"已處理 {chunk_idx + 1}/{len(chunks)} 個片段，已提取 {len(all_valid_questions)} 道題目"

                print(f"Chunk {chunk_idx + 1}: extracted {len(questions)} question(s)")

            print(f"[parse_question_from_markdown] Total: {len(all_valid_questions)} valid question(s) from {len(chunks)} chunk(s)")

            combined_raw = "\n\n---\n\n".join(all_raw_responses)

            if not all_valid_questions:
                error_detail = "; ".join(errors) if errors else "未知原因"
                yield (None, f"AI 解析結果中無有效題目。{error_detail}", combined_raw)
                return

            yield ({"questions": all_valid_questions}, "", combined_raw)

        except Exception as e:
            print(f"Markdown parsing failed: {type(e).__name__}: {e}")
            yield (None, f"解析失敗: {type(e).__name__}: {str(e)[:200]}", "")

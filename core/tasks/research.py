"""Research as a method: plan, look into one question at a time, see what is missing, write, check.

    PLAN         the task becomes a few questions with searches for each
    INVESTIGATE  one question at a time: search, read whole pages, write down each finding with its page and its exact words
    REVIEW       what is thin or contradictory becomes new questions, at most twice
    WRITE        the report, out of the findings alone; then what goes beyond them is taken back

What code can check is not asked of the model. The words a finding quotes are looked up on the page it names, and that page is opened if it had not
been. Sources get their numbers here and are listed here, so none can be made up. A question is not closed on less than two pages while there is time.
The state is on the task after every step: a restart goes on in the middle, and a note from the user reaches the step at work.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import unicodedata
from urllib.parse import urldefrag, urlsplit

from core import outcome
from core.swallowed import note as _swallowed
from core.tasks.brain import NoModel
from core.tasks.engine import _bullets, _hint, trim_turns
from core.tasks.store import read_json, write_json

MAX_SUBQ, MAX_GAPS, MAX_CYCLES = 8, 3, 2
MIN_SOURCES = 2                                                # pages read in full before a question may be closed
WRITE_SHARE, MIN_WRITE_SECONDS = 0.20, 45                      # of the time, kept for reviewing and writing
_FINDINGS_CAP = 60_000


def _asked(name: str, said: str, needed: list[str], **fields) -> dict:
    kinds = {key: {"type": "STRING", **({"enum": list(only)} if only else {})} for key, only in fields.items()}
    return {"name": name, "description": said, "parameters": {"type": "OBJECT", "properties": kinds, "required": needed}}


FINDING_DECL = _asked(
    "record_finding",
    "Write down one finding for the report. claim: the fact in your own words. source_url: the page it is from. quote: a short passage from that page, "
    "letter for letter, that supports it; it is looked up there. stance: supports, contradicts or context. date: when it happened or was published, if the "
    "page says so. What speaks against is written down too. The report is made of recorded findings and nothing else.",
    ["claim", "source_url", "quote"], claim=(), source_url=(), source_title=(), quote=(), stance=("supports", "contradicts", "context"), date=())
DONE_DECL = _asked(
    "subquestion_done", "Close this question. summary: what the evidence says, in one or two plain sentences in the task's language.",
    ["summary"], summary=(), confidence=("low", "medium", "high"))

_CHECK_LABEL = {"exact": "quote verified", "partial": "quote partly verified", "missing": "QUOTE NOT FOUND ON THE PAGE — unverified",
                "unread": "its page could not be read: not checked", "no-quote": "nothing quoted: not checked"}
_ADVICE = {"unread": " -- The page could not be read, so this finding counts as unverified.",
           "missing": " -- That quote is not on the page. Copy the exact words from the page, or this finding counts as unverified.",
           "no-quote": " -- Without a quote this finding counts as unverified; add the exact words."}


class _Stop(Exception):
    """The task was parked, cancelled or has failed: nothing more is done here."""


# ── words ────────────────────────────────────────────────────────────────────
def _words(text: str) -> list[str]:
    """Only the words: a page breaks its lines elsewhere, and a comma is easily lost. (Small İ is an i with a dot of its own; that goes too.)"""
    return re.findall(r"\w+", unicodedata.normalize("NFKC", str(text or "")).casefold().replace("\u0307", ""))


def quote_support(quote: str, page: str) -> str:
    """"exact", "partial" (a longer quote most of whose pieces are there) or "missing"."""
    words, there = _words(quote), f" {' '.join(_words(page))} "
    if not words or there.isspace():
        return "missing"
    if f" {' '.join(words)} " in there or " ".join(words) in there:
        return "exact"
    pieces = [" ".join(words[at:at + 6]) for at in range(0, len(words) - 5, 3)] if len(words) >= 8 else []
    return "partial" if pieces and sum(piece in there for piece in pieces) >= 0.6 * len(pieces) else "missing"


def parse_json(text: str):
    """The object in a model's answer, or None."""
    from core import gemini
    said = gemini.parse_json(str(text or ""))
    return said if isinstance(said, dict) else None


def _rows(text: str, key: str, needs: str) -> list[dict]:
    """The entries of a list in a model's answer that say what they must."""
    return [row for row in (parse_json(text) or {}).get(key) or () if isinstance(row, dict) and str(row.get(needs) or "").strip()]


def fix_citations(body: str, valid: set) -> str:
    """A number no source has becomes a question mark."""
    def one(cited) -> str:
        return "[" + ", ".join(n if int(n) in valid else "?" for n in re.findall(r"\d+", cited[1])) + "]"
    return re.sub(r"\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]", one, body)


def _plain(text: str, limit: int) -> str:
    line = " ".join(re.sub(r"[#*_`>|]+", " ", str(text or "")).split())
    return line[:limit - 1].rstrip() + "…" if len(line) > limit else line


def _url_key(url: str) -> str:
    """One page, one source: http/https, www, a closing slash and tracking marks do not make it another page."""
    url = urldefrag(str(url or "").strip())[0]
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return url.removesuffix("/")
    asked = "&".join(part for part in parts.query.split("&") if part and not re.match(r"(utm_\w+|gclid|fbclid|ref|igshid)=", part))
    return parts.netloc.lower().removeprefix("www.") + parts.path.rstrip("/") + (f"?{asked}" if asked else "")


def _question(number: int, said: dict, gap: bool = False) -> dict:
    return {"id": number, "q": _plain(said["q"], 300), "queries": [str(q)[:200] for q in said.get("queries") or ()][:4], "status": "pending", "rounds": 0,
            "summary": "", "confidence": "", "nudged": False, "gap": gap}


class ResearchRunner:
    def __init__(self, engine, tid: str, flags: dict, ask, tools, profile):
        self.e, self.tid, self.flags, self.ask, self.tools, self.profile = engine, tid, flags, ask, tools, profile
        self.store, self.wd = engine.store, engine.store.workdir(tid)
        (self.wd / "pages").mkdir(parents=True, exist_ok=True)
        tools.on_page = self._on_page
        used = self._task()["used"]
        self.used_s, self.rounds = float(used["seconds"]), int(used["rounds"])
        self._opened_to_check: set[str] = set()

    # ── the task and its clock ───────────────────────────────────────────────
    def _task(self) -> dict:
        """As it is on the disk now: the user may have added to it."""
        return self.store.get(self.tid)

    def _state(self) -> dict:
        """How far the research is: its phase, and the plan."""
        return self._task().get("research") or {}

    def _set(self, **fields) -> None:
        self.store.mutate(self.tid, lambda t: t.setdefault("research", {}).update(fields))

    def _mark(self, number: int, **fields) -> None:
        def change(task: dict) -> None:
            next(q for q in task["research"]["plan"]["subqs"] if q["id"] == number).update(fields)
        if "summary" in fields:
            fields["summary"] = _plain(fields["summary"], 400)
        self.store.mutate(self.tid, change)

    def _subq(self, number: int) -> dict:
        return next(q for q in self._state()["plan"]["subqs"] if q["id"] == number)

    def _all_s(self) -> float:
        return 60.0 * self._task()["budget"]["minutes"]

    def _free_s(self) -> float:
        """What is left for looking, beside the time kept for writing."""
        return self._all_s() - self.used_s - max(MIN_WRITE_SECONDS, WRITE_SHARE * self._all_s())

    def _spend(self, since: float, rounds: int = 0) -> None:
        self.used_s += max(self.e._clock() - since, 0.0)
        self.rounds += rounds
        self.e._account(self.tid, self.used_s, self.rounds)

    def _check(self) -> None:
        """Ends the work here when it is to end. A halt is no cancelling: the task goes on at the next start."""
        halted, cancelled = self.flags["halt"], self.flags["cancel"]
        if cancelled and not halted:
            self.e._finish(self.tid, "cancelled")
        if halted or cancelled:
            raise _Stop()

    def _to_the_end(self) -> bool:
        """The user wants the report now, or the time for looking is over."""
        return bool(self.flags["finish"] or self._task().get("wrap_up")) or self._free_s() <= 0

    def _say(self, text: str) -> None:
        self.e._event(self.tid, "progress", text)
        self.e._notify("progress", self.tid, text)

    def _news(self, turns: list | None = None) -> str:
        """Everything the user has added since; what is new also goes into the talk that is running."""
        notes = self._task().get("notes_in") or []
        if notes:
            def keep(task: dict) -> None:
                task.setdefault("research", {}).setdefault("user_updates", []).extend(notes)
                task["notes_in"] = task["notes_in"][len(notes):]
            self.store.mutate(self.tid, keep)
            if turns is not None:
                turns.append({"role": "user", "text": f"[UPDATE FROM THE USER, while you work]\n{_bullets(notes)}"})
        said = self._state().get("user_updates")
        return f"\n[UPDATES FROM THE USER]\n{_bullets(said)}" if said else ""

    # ── the model ────────────────────────────────────────────────────────────
    def _system(self, phase: str, orders: str) -> str:
        return f"{self.e._system_prompt(self._task(), self.profile, True)}\n\n[PHASE: {phase}]\n{orders.strip()}"

    def _once(self, phase: str, orders: str, said: str, *, must: bool = True) -> str:
        """One question without tools. Without `must` a model that does not answer costs only this question: the report is there already."""
        began, answer = self.e._clock(), None
        try:
            answer = self.ask(self._system(phase, orders), [{"role": "user", "text": said}], None)
        except NoModel as why:
            if must:
                self._spend(began)
                self.e._asleep(self.tid, why)
                raise _Stop() from None
            self.e._event(self.tid, "state", f"verification skipped: {str(why)[:120]}")
        self._spend(began, int(must))
        return (answer or {}).get("text") or ""

    # ── sources and findings, in the task's folder ───────────────────────────
    def _sources(self) -> dict:
        kept = read_json(self.wd / "sources.json", {})
        return kept if isinstance(kept, dict) else {}

    def _source(self, *urls: str, **known) -> dict:
        """The one entry of a page, under every address it was reached by; a new page gets the next number."""
        kept, keys = self._sources(), [_url_key(url) for url in urls]
        entry = next((kept[key] for key in keys if key in kept), None) or {"n": 1 + max((s["n"] for s in kept.values()), default=0), "url": urls[-1],
                                                                          "title": "", "read": False, "page": ""}
        known["title"] = entry["title"] or str(known.get("title") or "")[:200]
        entry.update(known)
        kept.update(dict.fromkeys(keys, entry))
        write_json(self.wd / "sources.json", kept)
        return entry

    def _on_page(self, requested: str, doc: dict) -> None:
        """core/tasks/tools.py has read a page: its text is kept, to look quotes up in."""
        name = hashlib.sha1(_url_key(doc["url"]).encode("utf-8")).hexdigest()[:16] + ".txt"
        (self.wd / "pages" / name).write_text(doc["text"], encoding="utf-8")
        self._source(requested, doc["url"], read=True, page=name, title=doc.get("title"))

    def _page_text(self, url: str) -> str:
        page = (self._sources().get(_url_key(url)) or {}).get("page")
        try:
            return (self.wd / "pages" / page).read_text(encoding="utf-8") if page else ""
        except OSError as exc:
            _swallowed(exc)
            return ""

    def _findings(self) -> list[dict]:
        file, out = self.wd / "findings.jsonl", []
        for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else ():
            try:
                out.append(json.loads(line))
            except ValueError as exc:                          # the power went while it was written
                _swallowed(exc)
        return out

    def _record(self, number: int, args: dict) -> str:
        def said(key: str, most: int) -> str:
            return " ".join(str(args.get(key) or "").split())[:most]
        claim, quote, url = said("claim", 700), said("quote", 500), str(args.get("source_url") or "").strip()
        if not claim or not url.startswith(("http://", "https://")):
            return outcome.failed("record_finding", "give the claim and source_url, the web address it stands at")
        page = self._page_text(url)
        if not page and "fetch_page" in self.tools.names and _url_key(url) not in self._opened_to_check:
            self._opened_to_check.add(_url_key(url))
            self.e._event(self.tid, "tool", f"fetch_page {url[:120]} (to check a quote)")
            self.tools.execute("fetch_page", dict(url=url))    # kept by _on_page
            page = self._page_text(url)
        source = self._source(url, title=args.get("source_title"))
        support = "unread" if not page else quote_support(quote, page) if quote else "no-quote"
        finding = {"n": source["n"], "subq": number, "claim": claim, "quote": quote, "support": support, "stance": said("stance", 12) or "supports", "date": said("date", 40)}
        with (self.wd / "findings.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(finding, ensure_ascii=False) + "\n")
        self.e._event(self.tid, "finding", f"[{source['n']}] {claim}")
        return outcome.done("record_finding", source=source["n"], quote_check=support) + _ADVICE.get(support, "")

    def _digest(self, numbers: dict | None = None) -> str:
        """Every question with its findings, for the model; `numbers`: the sources as the report counts them."""
        findings, lines = self._findings(), []
        for q in self._state()["plan"]["subqs"]:
            lines.append(f"\n## Question {q['id']}: {q['q']}")
            if q["summary"]:
                lines.append(f"(summary: {q['summary']}; confidence: {q['confidence'] or '?'})")
            for f in findings:
                if f["subq"] == q["id"]:
                    more = (f" [{f['stance']}]" if f["stance"] != "supports" else "", f" {f['claim']}", f' — "{f["quote"]}"' if f["quote"] else "", f" ({f['date']})" if f["date"] else "")
                    lines.append(f"[{(numbers or {}).get(f['n'], f['n'])}]{''.join(more)} · {_CHECK_LABEL.get(f['support'], f['support'])}")
        text = "\n".join(lines).strip()
        return text if len(text) <= _FINDINGS_CAP else text[:_FINDINGS_CAP] + "\n[findings list truncated]"

    # ── step by step ─────────────────────────────────────────────────────────
    def run(self) -> None:
        self.e._begin(self.tid, self._task())
        steps = {"plan": self._plan, "investigate": self._investigate, "review": self._review}

        def next_step():
            self._check()
            if self.flags["finish"] or self._task().get("wrap_up"):
                return None
            return steps.get(self._state().get("phase") or "plan")
        with contextlib.suppress(_Stop):
            while step := next_step():
                step()
            self._write()

    def _plan(self) -> None:
        task = self._task()
        most = next((n for minutes, n in ((3, 2), (12, 4), (40, 6)) if task["budget"]["minutes"] <= minutes), MAX_SUBQ)
        said = self._once("PLAN", f"""
Plan the research; do not answer yet. Divide the task into at most {most} questions which together answer it completely, the most important first.
Give each two to four searches, in the language the subject is best written about in, and in the task's own where that helps.
Return ONLY this JSON object:
{{"goal": "the task in one sentence", "report_language": "the language the task is written in", "complete_answer": "what a complete answer has to contain",
  "subquestions": [{{"q": "...", "queries": ["...", "..."]}}]}}""", f"[TASK]\n{task['task']}{self._news()}")
        plan = parse_json(said) or {}
        questions = _rows(said, "subquestions", "q")[:most] or [{"q": task["task"]}]
        plan = {"goal": str(plan.get("goal") or task["task"])[:600], "language": str(plan.get("report_language") or "")[:40],
                "complete": str(plan.get("complete_answer") or "")[:800], "subqs": [_question(i, q) for i, q in enumerate(questions, 1)]}
        write_json(self.wd / "plan.json", plan)
        self._set(phase="investigate", plan=plan, cycle=0)
        self._say(f"Plan: {len(plan['subqs'])} questions — " + " | ".join(q["q"] for q in plan["subqs"]))

    def _investigate(self) -> None:
        for q in self._state()["plan"]["subqs"]:
            self._check()
            if q["status"] != "done" and not self._to_the_end():
                self._look_into(q["id"])
        for q in self._state()["plan"]["subqs"]:
            if q["status"] != "done":
                self._mark(q["id"], status="done", confidence=q["confidence"] or "low", summary=q["summary"] or "not investigated: out of time")
        self._set(phase="write" if self._to_the_end() else "review")

    def _look_into(self, number: int) -> None:
        plan, q = self._state()["plan"], self._subq(number)
        open_ = sum(other["status"] != "done" for other in plan["subqs"]) or 1
        seconds = max(self._free_s() / open_, 30.0)            # its share of what is left
        rounds = min(max((self._task()["budget"]["rounds"] - self.rounds) // open_, 3), 30)
        used_s, used_r, key = self.used_s, self.rounds, f"sq{number}"
        turns = self.store.load_turns(self.tid, key)
        if not turns:
            listed = "\n".join(f"  {other['id']}. {other['q']}" + "  (done)" * (other["status"] == "done") for other in plan["subqs"])
            turns.append({"role": "user", "text": f"[RESEARCH GOAL] {plan['goal']}\n[THE PLAN]\n{listed}\n\n[NOW: QUESTION {number}] {q['q']}\n"
                          f"Suggested searches: {'; '.join(q['queries']) or 'your own'}\nTime for this question: about {seconds / 60:.1f} minutes, {rounds} rounds.{self._news()}"})
            self.store.save_turns(self.tid, turns, key)
        self.e._event(self.tid, "progress", f"Question {number}: {q['q']}")
        system = self._system("INVESTIGATE", f"""
Look into ONE question of the plan.
- Search with search_web, in several wordings and other languages where that helps, and OPEN the best results with fetch_page before you write anything down
  from them. Prefer where it was first said: the study, the official page, the announcement. Mind how old it is.
- Write down every useful fact with record_finding: the claim, its source_url, and a short quote copied letter for letter. What speaks against it as well.
- The question is answered when {MIN_SOURCES} or 3 pages that do not depend on each other have been read and written down, or when nothing new turns up.
  Then call subquestion_done.
- Only what was written down reaches the report, which is not written here.""")
        tools, done, warned = self.tools.declarations(), {}, 0
        while True:
            self._check()
            self._news(turns)
            over = self._to_the_end() or self.used_s - used_s >= seconds or self.rounds - used_r >= rounds
            if over:
                warned += 1
                if warned > 2:
                    self._mark(number, status="done", confidence="low", summary="closed for time before a summary was written")
                    return
                turns.append({"role": "user", "text": "[WRAP UP THIS QUESTION] Its time is over. Write down the findings you have not recorded yet, then call subquestion_done."})
            began = self.e._clock()
            try:
                reply = self.ask(system, trim_turns(turns), [*([] if over else tools), FINDING_DECL, DONE_DECL])
            except NoModel as why:
                self._spend(began)
                self.e._asleep(self.tid, why)
                raise _Stop() from None
            text, calls = reply.get("text") or "", reply.get("calls") or []
            turns.append({"role": "model", "text": text, "calls": calls})
            if not calls:
                self._mark(number, status="done", summary=text, confidence="")
                self.store.save_turns(self.tid, turns, key)
                self._spend(began, 1)
                return
            if text:
                self._say(text)
            results: list[dict] = []
            closed = False
            for call in calls:
                if self.flags["halt"] or self.flags["cancel"]:
                    break
                name, args = call["name"], dict(call.get("args") or {})
                if name == "record_finding":
                    result = self._record(number, args)
                elif name == "subquestion_done":
                    early = not over and self.used_s - used_s < 0.6 * seconds
                    result, closed = self._close(number, args, early)
                else:
                    asked = name + json.dumps(args, sort_keys=True, ensure_ascii=False)
                    if asked not in done:
                        self.e._event(self.tid, "tool", f"{name} {_hint(args)}")
                        done[asked] = self.tools.execute(name, args)
                    result = done[asked]
                results.append({"id": call["id"], "name": name, "result": result})
            if len(results) < len(calls):                      # stopped in the middle: this round is as if it had not been
                del turns[-1]
                self.store.save_turns(self.tid, turns, key)
                continue
            turns.append(dict(role="tool", results=results))
            self.store.save_turns(self.tid, turns, key)
            self._mark(number, rounds=int(self._subq(number)["rounds"]) + 1)
            self._spend(began, 1)
            if closed:
                return

    def _close(self, number: int, args: dict, early: bool) -> tuple[str, bool]:
        """(what the model is told, is it closed). Once it is sent back for more, when there is time and hardly a page was read."""
        read = {source["n"] for source in self._sources().values() if source["read"]}
        pages = len(read & {f["n"] for f in self._findings() if f["subq"] == number})
        if early and pages < MIN_SOURCES and not self._subq(number)["nudged"]:
            self._mark(number, nudged=True)
            return outcome.failed("subquestion_done", f"not yet: findings for this question come from {pages} page(s) read in full. Read at least {MIN_SOURCES - pages} more "
                                  "independent source(s) with fetch_page and record what they say — unless you have searched and there are none; then call this again and say so."), False
        self._mark(number, status="done", summary=str(args.get("summary") or ""), confidence=str(args.get("confidence") or "")[:8])
        return outcome.done("subquestion_done", question=number), True

    def _review(self) -> None:
        state = self._state()
        plan, cycle = state["plan"], int(state.get("cycle") or 0)
        if cycle >= MAX_CYCLES or self._free_s() <= 0.5 * max(MIN_WRITE_SECONDS, WRITE_SHARE * self._all_s()):
            self._set(phase="write")
            return
        orders = f"""
Hold the evidence against the goal. Look for questions with little or no evidence, claims that rest on a single or an unverified source, contradictions that are
still open, and whatever a complete answer needs and has not got ({plan['complete'] or 'use judgement'}).
Return ONLY this JSON object: {{"gaps": [{{"q": "a new, precise question", "queries": ["..."], "why": "..."}}]}} — at most {MAX_GAPS}, and an empty list when the
evidence is enough."""
        evidence = f"[GOAL] {plan['goal']}{self._news()}\n\n[FINDINGS]\n{self._digest()}"
        gaps = _rows(self._once("REVIEW", orders, evidence), "gaps", "q")
        left = self._all_s() - self.used_s
        if not gaps and left > 0.5 * self._all_s() and not state.get("deepened"):
            self._set(deepened=True)                           # the user has given this time on purpose: once, it is asked what would make it better
            gaps = _rows(self._once("REVIEW", orders, f"{evidence}\n\n[TIME] About {left / 60:.0f} minutes are left. Before the report is written, name up to {MAX_GAPS} further "
                                    "questions that would improve it most: a second, independent source for what rests on one; evidence that could speak against the findings; "
                                    "what has changed lately; what a careful reader would ask next. The same JSON; an empty list only if nothing would add anything."), "gaps", "q")
        first = 1 + max(q["id"] for q in plan["subqs"])
        new = [_question(number, gap, gap=True) for number, gap in enumerate(gaps[:MAX_GAPS], first)]

        def go_on(task: dict) -> None:
            task["research"]["plan"]["subqs"].extend(new)
            task["research"].update(phase="investigate" if new else "write", cycle=cycle + 1)
        self.store.mutate(self.tid, go_on)
        self._say(f"Review: {len(new)} gap(s) to close — " + " | ".join(q["q"] for q in new) if new else "Review: the evidence covers the question")

    def _write(self) -> None:
        task, state = self._task(), self._state()
        if not state.get("plan"):                              # wanted at once, before there was a plan
            self._set(plan={"goal": task["task"], "language": "", "complete": "", "subqs": []})
            state = self._state()
        plan, findings = state["plan"], self._findings()
        sources = {source["n"]: source for source in self._sources().values()}
        numbers = {old: new for new, old in enumerate(dict.fromkeys(f["n"] for f in findings if f["n"] in sources), 1)}
        language, evidence = plan["language"] or "the language the task is written in", self._digest(numbers)
        body = fix_citations(self._once("WRITE", f"""
Write the report out of the FINDINGS below and nothing else, all of it in {language}, the remarks on what could not be verified included.
With Markdown headings: first a short summary that answers the question; then the findings, ordered by subject and not by when they were found; then where the
sources disagree and what remains uncertain.
Cite with the numbers in square brackets, [3] or [3, 5], and only numbers from the list. A finding marked unverified may be used, with a short remark that it
could not be confirmed. No title and no list of sources: both are added for you.""",
                             f"[TASK]\n{task['task']}{self._news()}\n\n[GOAL] {plan['goal']}\n\n[FINDINGS]\n{evidence or '(nothing was recorded)'}").strip()
                             or "No report could be written.", set(numbers.values()))
        if findings and self._all_s() - self.used_s > 20:
            body = self._verified(body, evidence, language, set(numbers.values()))
        self._set(phase="done")
        read, proven = sum(sources[n]["read"] for n in numbers), sum(f["support"] in ("exact", "partial") for f in findings)
        listed = [f"{new}. {sources[old]['title'] or sources[old]['url']} — {sources[old]['url']}" + "  *(search result only)*" * (not sources[old]["read"]) for old, new in numbers.items()]
        self.e._complete(self.tid, "\n\n".join((
            body, "## Sources", "\n".join(listed) or "_No sources were recorded._", "## Method",
            f"{len(findings)} findings from {len(numbers)} sources ({read} read in full); {proven} of {len(findings)} quotes verified against the page; "
            f"{int(state.get('cycle') or 0)} review cycle(s).",
            "\n".join(f"- {q['q']}" + f" · {q['confidence']}" * bool(q["confidence"]) for q in plan["subqs"]))))

    def _verified(self, body: str, evidence: str, language: str, numbers: set) -> str:
        """The report without what goes beyond the findings. If no model answers now, it stays as it is."""
        said = self._once("VERIFY", """
Hold the REPORT against the FINDINGS. List only statements the findings contradict, or that claim more than any of them says (a number, a date, a comparison
none gives). A statement whose finding is unverified is not listed for that, when the report says so.
Return ONLY this JSON: {"unsupported": [{"statement": "...", "why": "..."}]} — an empty list when the report stays within its findings.""",
                          f"[REPORT]\n{body}\n\n[FINDINGS]\n{evidence}", must=False)
        beyond = _rows(said, "unsupported", "statement")[:8]
        if not beyond:
            if said:
                self._say("Verified: the report stays within its findings")
            return body
        listed = _bullets(f"{row['statement']} ({row.get('why', '')})" for row in beyond)
        better = self._once("REVISE", f"""
Correct the report: bring each listed statement back to what the findings say, or take it out. Change nothing else; keep it in {language}, with its headings
and [n] citations. Return the whole report and nothing beside it.""", f"[REPORT]\n{body}\n\n[UNSUPPORTED]\n{listed}\n\n[FINDINGS]\n{evidence}", must=False).strip()
        if len(better) <= 0.5 * len(body):                     # cut off, or an answer about the report
            return body
        self._say(f"Verified: {len(beyond)} statement(s) corrected")
        return fix_citations(better, numbers)

"""Work that takes long and is done while the talk goes on: research, a draft, a list of many things.

A task has a role (agents/*.md), goes on round by round, is on the disk after each of them and ends in something written. Where what stands:
engine.py whose turn it is, its time and its end · brain.py one question to a model · tools.py what such a task may use ·
research.py the method of a research · web.py pages and PDFs of the open web · store.py the records · agents.py the roles ·
desktop.py how the user hears of it.
"""
from core.tasks.engine import ACTIVE, TaskEngine  # noqa: F401

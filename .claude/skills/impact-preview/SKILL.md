---
name: impact-preview
description: Use when someone asks who or what a data model change affects, or before sending a change that drops, renames, narrows or tightens something.
---

# Impact preview

Show what a drafted change does downstream, before there is a pull request.

1. Run `python -m tools.preview` with the repository's virtual environment (see
   `CLAUDE.md`). It reads the working tree, so nothing needs committing.
2. Tell the person, in plain words:
   - what changed, and its change class;
   - which tables, views and reports use it, and which of those links are
     synthetic;
   - what you cannot know. "Unknown" is not "safe": lineage is partial, and use
     of a column inside a view is judged by its name.
3. For every view that depends on a changed column, read its `sql` in
   `models/`. If the change would break it, propose the updated SQL and, once
   the person agrees, edit that view's model in the same change. If they accept
   the breakage instead, note it for the pull request description.
4. If something downstream uses what is being dropped, renamed, narrowed or
   tightened, ask for the reason and who has been told. That becomes the
   `Justification:` line of the pull request. Never write one yourself without
   the person's reason.
5. Suggest a way that breaks less when there is one, such as adding the new
   column and keeping the old one for a while.

# Repository index

This index lists what each folder holds. The [README](../README.md#docs) says which guide answers which question. The [repo map](repo-atlas/map.html) shows how the parts fit together.

| Group | Directory | Contents |
|---|---|---|
| Start here | [`./`](../) | README, changelog, version, agent entry point, the `trailhead` command and `install.sh` |
| Map skill | [`skills/repo-atlas/`](../skills/repo-atlas/) | Steps the agent follows to make or update a map |
| Map skill | [`skills/repo-atlas/scripts/`](../skills/repo-atlas/scripts/) | Map check, layout, line checks, page rendering, and the Pages and README steps |
| Map skill | [`skills/repo-atlas/template/`](../skills/repo-atlas/template/) | HTML, CSS and JavaScript of the map page |
| Quiz skill | [`skills/repo-quiz/`](../skills/repo-quiz/) | Steps the agent follows to make or update a quiz |
| Quiz skill | [`skills/repo-quiz/scripts/`](../skills/repo-quiz/scripts/) | Quiz check and page rendering |
| Quiz skill | [`skills/repo-quiz/template/`](../skills/repo-quiz/template/) | HTML, CSS and JavaScript of the quiz page |
| Shared code | [`shared/scan/`](../shared/scan/) | Scanner that collects facts about a repo |
| Shared code | [`shared/schema/`](../shared/schema/) | Formats of `facts.json`, `map.json` and `quiz.json` |
| Plugin | [`.claude-plugin/`](../.claude-plugin/) | Plugin and marketplace manifests |
| Testing | [`tests/`](../tests/) | Tests for every script, the installer and this index |
| Testing | [`tests/fixtures/`](../tests/fixtures/) | Sample repos with their expected facts, maps and quiz |
| Testing | [`tests/fixtures/shapes/`](../tests/fixtures/shapes/) | Made-up maps that test the layout |
| Developer tools | [`tools/`](../tools/) | Scripts that screenshot, measure and check rendered pages in a browser |
| Guides | [`docs/`](./) | User, developer and design guides, build plans, roadmap and this index. GitHub Pages publishes this folder |
| Guides | [`.agent-rules/`](../.agent-rules/) | Rules that `AGENTS.md` tells agents to read, by topic |
| Guides | [`.agent-rules/ai-guidance/`](../.agent-rules/ai-guidance/) | How to change those rules, with the toolkit's lock file and ledger |
| Generated | [`docs/repo-atlas/`](repo-atlas/) | Visual map of this repo, built from its tracked files and docs. Do not edit. Run the repo-atlas skill to update it |
| Generated | [`docs/repo-quiz/`](repo-quiz/) | Quiz built from the map. Do not edit. Run the repo-quiz skill to update it |

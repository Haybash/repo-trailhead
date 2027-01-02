# Changelog

Changes a mapped repo would notice: new page features, changed links, format versions. Each
version is a `## X.Y.Z` heading, newest first, and matches the `VERSION` file. `trailhead
refresh` prints the lines of every version newer than the one that drew a map.

## 0.4.0 (2027-01-02)

- The atlas skill offers to add a rule to your repo's agent instructions, so that agents update the map after they change folders. Ask for an update of the map to get the offer.

## 0.3.1 (2027-01-01)

- Publishing updated README links and a generated Pages redirect no longer makes the map look stale.
- The atlas skill updates the quiz's versioned map link after a redraw even when questions stay the same.
- The README command suggested by `refresh` keeps your `--out` folder and quotes paths with spaces.

## 0.3.0 (2027-01-01)

- Use `--version-links` with `refresh`, `quiz render`, `pages` and `readme` to give browsers a new Pages link when the linked HTML changes.

## 0.2.0 (2026-12-18)

- `trailhead refresh` re-draws a map and its quiz with the current trailhead in one command,
  and says whether the content needs a skill run.
- Maps record the trailhead version that drew them: `repo.drawn_by` and the page footer read
  `v0.2.0 (commit)`.
- A re-draw no longer stops on a top-level folder or doc added since the map was made: it notes
  it and asks for a skill run.
- `trailhead readme` adds or updates links to the map and the quiz at the top of the README,
  between `<!-- trailhead:start -->` and `<!-- trailhead:end -->` markers.

## 0.1.0

- The atlas page with Overview, Details and Sources, sub-maps, a light and dark switch, and a
  zoom bar with fit-to-view.
- The quiz page, and the map's "Quiz me" link.
- GitHub and GitLab links for files outside `docs/` on Pages, and `trailhead pages`.
- Maps drawn at this version record only the trailhead commit in `repo.drawn_by`.

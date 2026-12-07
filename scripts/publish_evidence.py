"""
The Narrative Forces Doctrine
Evidence Publishing Engine

Publishes scheduled Evidence articles, updates the Evidence
archive, and removes development-only indexing restrictions.

All publication times must include an explicit UTC offset.
"""

import argparse
import html
import re

from datetime import datetime, timezone
from pathlib import Path


# --------------------------------------------------
# REPOSITORY PATHS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent

ARCHIVE_PATH = ROOT / "evidence" / "index.html"


# --------------------------------------------------
# PUBLICATION REGISTRY
# --------------------------------------------------

EVIDENCE = [

    {
        "slug": "a-writer-can-make-anything-happen",

        "title": "A Writer Can Make Anything Happen",

        "force": "Escalation",

        "force_class": "force-escalation",

        "author": "A. E. Genovese",

        "description": (
            "An examination of authorial freedom, inheritance, "
            "and the conditions under which new pressure "
            "escalates a narrative."
        ),

        "publish_at": "2026-12-15T06:00:00-08:00",

        "enabled": True,
    },

]


# --------------------------------------------------
# ARCHIVE MARKERS
# --------------------------------------------------

NOTICE_START = "<!-- ARCHIVE NOTICE START -->"
NOTICE_END = "<!-- ARCHIVE NOTICE END -->"

ENTRIES_START = "<!-- EVIDENCE ENTRIES START -->"
ENTRIES_END = "<!-- EVIDENCE ENTRIES END -->"


# --------------------------------------------------
# INDEXING RESTRICTIONS
# --------------------------------------------------

DEVELOPMENT_BLOCK = re.compile(
    r'<!--\s*DEVELOPMENT ONLY\s*'
    r'Remove both directives when this Evidence piece '
    r'is published\.\s*-->\s*'
    r'<meta name="robots" content="noindex, nofollow" />\s*'
    r'<meta name="googlebot" content="noindex, nofollow" />'
)

NOINDEX_TAG = re.compile(
    r'<meta\b[^>]*\bcontent\s*=\s*["\']'
    r'[^"\']*\bnoindex\b[^"\']*["\'][^>]*>',
    re.IGNORECASE,
)


# --------------------------------------------------
# PUBLICATION TIME
# --------------------------------------------------

def publication_time(entry):

    timestamp = datetime.fromisoformat(
        entry["publish_at"]
    )

    if timestamp.utcoffset() is None:
        raise ValueError(
            f"Missing timezone: {entry['slug']}"
        )

    return timestamp


def publication_date(entry):

    date = publication_time(entry)

    return (
        f"{date.strftime('%B')} "
        f"{date.day}, "
        f"{date.year}"
    )


# --------------------------------------------------
# VALIDATION
# --------------------------------------------------

def validate_registry():

    slugs = set()

    for entry in EVIDENCE:

        slug = entry["slug"]

        if not re.fullmatch(
            r"[a-z0-9]+(?:-[a-z0-9]+)*",
            slug
        ):
            raise ValueError(
                f"Invalid Evidence slug: {slug}"
            )

        if slug in slugs:
            raise ValueError(
                f"Duplicate Evidence slug: {slug}"
            )

        slugs.add(slug)

        if not re.fullmatch(
            r"force-[a-z0-9-]+",
            entry["force_class"]
        ):
            raise ValueError(
                f"Invalid Force class: {slug}"
            )

        publication_time(entry)

        article_path = (
            ROOT
            / "evidence"
            / slug
            / "index.html"
        )

        if not article_path.is_file():
            raise FileNotFoundError(
                f"Missing Evidence article: {article_path}"
            )


def validate_markers(source):

    markers = [
        NOTICE_START,
        NOTICE_END,
        ENTRIES_START,
        ENTRIES_END,
    ]

    for marker in markers:

        if source.count(marker) != 1:
            raise ValueError(
                f"Missing or duplicate archive marker: {marker}"
            )

    positions = [
        source.index(marker)
        for marker in markers
    ]

    if positions != sorted(positions):
        raise ValueError(
            "Archive markers are out of order."
        )


# --------------------------------------------------
# ARCHIVE ENTRY GENERATOR
# --------------------------------------------------

def render_entry(entry):

    slug = html.escape(
        entry["slug"],
        quote=True
    )

    title = html.escape(
        entry["title"]
    )

    force = html.escape(
        entry["force"]
    )

    force_class = html.escape(
        entry["force_class"],
        quote=True
    )

    author = html.escape(
        entry["author"]
    )

    description = html.escape(
        entry["description"]
    )

    date = publication_date(entry)

    iso_date = publication_time(
        entry
    ).date().isoformat()

    url = f"/evidence/{slug}/"

    return f"""
      <article
        class="evidence-entry"
        id="{slug}"
      >

        <div class="archive-grid">

          <div class="entry-meta">

            <p class="entry-force {force_class}">
              {force}
            </p>

            <time
              class="entry-date"
              datetime="{iso_date}"
            >
              {date}
            </time>

          </div>

          <div class="entry-content">

            <h3 class="entry-title">

              <a href="{url}">
                {title}
              </a>

            </h3>

            <p class="entry-author">
              {author}
            </p>

            <p class="entry-description">
              {description}
            </p>

            <a
              class="text-link"
              href="{url}"
            >
              Read Evidence
            </a>

          </div>

        </div>

      </article>
"""


# --------------------------------------------------
# ARCHIVE UPDATES
# --------------------------------------------------

def replace_region(
    source,
    start_marker,
    end_marker,
    content
):

    start = (
        source.index(start_marker)
        + len(start_marker)
    )

    end = source.index(
        end_marker,
        start
    )

    return (
        source[:start]
        + "\n"
        + content
        + "\n      "
        + source[end:]
    )


def render_archive(source, published):

    validate_markers(source)

    if not published:
        return source

    entries = sorted(
        published,
        key=publication_time,
        reverse=True
    )

    listings = "\n".join(
        render_entry(entry)
        for entry in entries
    )

    source = replace_region(
        source,
        NOTICE_START,
        NOTICE_END,
        ""
    )

    source = replace_region(
        source,
        ENTRIES_START,
        ENTRIES_END,
        listings
    )

    return source


# --------------------------------------------------
# ARTICLE PUBLICATION
# --------------------------------------------------

def prepare_article(entry):

    path = (
        ROOT
        / "evidence"
        / entry["slug"]
        / "index.html"
    )

    original = path.read_text(
        encoding="utf-8"
    )

    updated = DEVELOPMENT_BLOCK.sub(
        "",
        original
    )

    head = updated.split(
        "</head>",
        1
    )[0]

    if NOINDEX_TAG.search(head):
        raise ValueError(
            "Unrecognized indexing restriction in "
            f"{entry['slug']}. "
            "Publication stopped for manual review."
        )

    return path, original, updated


# --------------------------------------------------
# PUBLICATION ENGINE
# --------------------------------------------------

def publish(now, dry_run=False):

    validate_registry()

    archive_original = ARCHIVE_PATH.read_text(
        encoding="utf-8"
    )

    validate_markers(archive_original)

    published = [

        entry

        for entry in EVIDENCE

        if entry["enabled"]

        and publication_time(entry) <= now

    ]

    print(
        f"Publication check: {now.isoformat()}"
    )

    print(
        f"Eligible articles: {len(published)}"
    )

    for entry in EVIDENCE:

        status = (
            "ELIGIBLE"
            if entry in published
            else "PENDING"
        )

        print(
            f"[{status}] "
            f"{entry['title']} — "
            f"{entry['publish_at']}"
        )

    if not published:

        print(
            "No Evidence is due for publication."
        )

        return

    changes = []

    # Prepare and validate every article before
    # writing any changes to the repository.

    for entry in published:

        path, original, updated = prepare_article(
            entry
        )

        if updated != original:

            changes.append(
                (path, updated)
            )

    archive_updated = render_archive(
        archive_original,
        published
    )

    if archive_updated != archive_original:

        changes.append(
            (ARCHIVE_PATH, archive_updated)
        )

    if not changes:

        print(
            "Evidence archive is already up to date."
        )

        return

    for path, updated in changes:

        relative_path = path.relative_to(ROOT)

        if dry_run:

            print(
                f"[DRY RUN] Would update: "
                f"{relative_path}"
            )

        else:

            path.write_text(
                updated,
                encoding="utf-8"
            )

            print(
                f"Updated: {relative_path}"
            )

    if dry_run:

        print(
            "Dry run complete. "
            "No files were modified."
        )

    else:

        print(
            "Evidence publication files prepared."
        )


# --------------------------------------------------
# COMMAND LINE
# --------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description="Publish scheduled Evidence."
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying files."
    )

    parser.add_argument(
        "--as-of",
        help=(
            "Simulate a publication time. "
            "Requires --dry-run and a UTC offset."
        )
    )

    args = parser.parse_args()

    if args.as_of and not args.dry_run:

        parser.error(
            "--as-of requires --dry-run."
        )

    if args.as_of:

        now = datetime.fromisoformat(
            args.as_of
        )

        if now.utcoffset() is None:

            parser.error(
                "--as-of requires a UTC offset."
            )

    else:

        now = datetime.now(
            timezone.utc
        )

    publish(
        now,
        dry_run=args.dry_run
    )


if __name__ == "__main__":

    main()

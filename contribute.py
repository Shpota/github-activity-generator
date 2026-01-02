#!/usr/bin/env python
import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from random import randint
from subprocess import Popen
from threading import Lock

# Try to import tqdm for progress bar, fallback to simple progress if not available
try:
    from tqdm import tqdm

    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False
    print("Note: Install 'tqdm' for a better progress bar experience: pip install tqdm")

# Global lock for git operations to avoid conflicts
git_lock = Lock()


def main(def_args=sys.argv[1:]):
    args = arguments(def_args)
    curr_date = datetime.now()
    directory = "repository-" + curr_date.strftime("%Y-%m-%d-%H-%M-%S")
    repository = args.repository
    user_name = args.user_name
    user_email = args.user_email
    if repository is not None:
        start = repository.rfind("/") + 1
        end = repository.rfind(".")
        directory = repository[start:end]
    no_weekends = args.no_weekends
    frequency = args.frequency
    days_before = args.days_before
    if days_before < 0:
        sys.exit("days_before must not be negative")
    days_after = args.days_after
    if days_after < 0:
        sys.exit("days_after must not be negative")

    # Initialize repository
    os.mkdir(directory)
    os.chdir(directory)
    run(["git", "init", "-b", "main"])

    if user_name is not None:
        run(["git", "config", "user.name", user_name])

    if user_email is not None:
        run(["git", "config", "user.email", user_email])

    # Collect all commits to be made
    start_date = curr_date.replace(hour=20, minute=0) - timedelta(days_before)
    commits_to_make = []

    for day in (start_date + timedelta(n) for n in range(days_before + days_after)):
        if (not no_weekends or day.weekday() < 5) and randint(0, 100) < frequency:
            for commit_time in (
                day + timedelta(minutes=m) for m in range(contributions_per_day(args))
            ):
                commits_to_make.append(commit_time)

    total_commits = len(commits_to_make)
    print(f"\nGenerating {total_commits} commits...")

    # Use multithreading to process commits
    max_workers = args.threads if hasattr(args, "threads") else args.max_threads

    if TQDM_AVAILABLE:
        # Use tqdm progress bar
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(contribute, commit_time)
                for commit_time in commits_to_make
            ]

            with tqdm(  # type: ignore[misc]
                total=total_commits, desc="Creating commits", unit="commit"
            ) as pbar:
                for future in as_completed(futures):
                    try:
                        future.result()
                        pbar.update(1)
                    except Exception as e:
                        print(f"\nError creating commit: {e}")
    else:
        # Fallback to simple progress indicator
        completed = 0
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(contribute, commit_time)
                for commit_time in commits_to_make
            ]

            for future in as_completed(futures):
                try:
                    future.result()
                    completed += 1
                    progress = (completed / total_commits) * 100
                    print(
                        f"\rProgress: {completed}/{total_commits} commits ({progress:.1f}%)",
                        end="",
                        flush=True,
                    )
                except Exception as e:
                    print(f"\nError creating commit: {e}")
        print()  # New line after progress

    if repository is not None:
        print("\nPushing to remote repository...")
        run(["git", "remote", "add", "origin", repository])
        run(["git", "branch", "-M", "main"])
        run(["git", "push", "-u", "origin", "main"])

    print("\nRepository generation " + "\x1b[6;30;42mcompleted successfully\x1b[0m!")


def contribute(date):
    """Create a single commit with thread-safe git operations"""
    # Write to file (thread-safe as each write appends)
    with git_lock:
        with open(os.path.join(os.getcwd(), "README.md"), "a") as file:
            file.write(message(date) + "\n\n")
        run(["git", "add", "."])
        run(
            [
                "git",
                "commit",
                "-m",
                '"%s"' % message(date),
                "--date",
                date.strftime('"%Y-%m-%d %H:%M:%S"'),
            ]
        )


def run(commands):
    """Execute git command"""
    Popen(commands).wait()


def message(date):
    """Generate commit message"""
    return date.strftime("Contribution: %Y-%m-%d %H:%M")


def contributions_per_day(args):
    """Calculate random number of contributions per day"""
    max_c = args.max_commits
    if max_c > 20:
        max_c = 20
    if max_c < 1:
        max_c = 1
    return randint(1, max_c)


def arguments(argsval):
    """Parse command line arguments"""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-nw",
        "--no_weekends",
        required=False,
        action="store_true",
        default=False,
        help="""do not commit on weekends""",
    )
    parser.add_argument(
        "-mc",
        "--max_commits",
        type=int,
        default=10,
        required=False,
        help="""Defines the maximum amount of commits a day the script can make.
        Accepts a number from 1 to 20. If N is specified the script commits
        from 1 to N times a day. The exact number of commits is defined randomly
        for each day. The default value is 10.""",
    )
    parser.add_argument(
        "-fr",
        "--frequency",
        type=int,
        default=80,
        required=False,
        help="""Percentage of days when the script performs commits. If N is
        specified, the script will commit N%% of days in a year. The default
        value is 80.""",
    )
    parser.add_argument(
        "-r",
        "--repository",
        type=str,
        required=False,
        help="""A link on an empty non-initialized remote git repository. If
        specified, the script pushes the changes to the repository. The link is
        accepted in SSH or HTTPS format. For example: git@github.com:user/repo.git
        or https://github.com/user/repo.git""",
    )
    parser.add_argument(
        "-un",
        "--user_name",
        type=str,
        required=False,
        help="""Overrides user.name git config. If not specified, the global
        config is used.""",
    )
    parser.add_argument(
        "-ue",
        "--user_email",
        type=str,
        required=False,
        help="""Overrides user.email git config. If not specified, the global
        config is used.""",
    )
    parser.add_argument(
        "-db",
        "--days_before",
        type=int,
        default=365,
        required=False,
        help="""Specifies the number of days before the current date when the
        script will start adding commits. For example: if it is set to 30 the
        first commit date will be the current date minus 30 days.""",
    )
    parser.add_argument(
        "-da",
        "--days_after",
        type=int,
        default=0,
        required=False,
        help="""Specifies the number of days after the current date until which
        the script will be adding commits. For example: if it is set to 30 the
        last commit will be on a future date which is the current date plus 30
        days.""",
    )
    parser.add_argument(
        "-t",
        "--max_threads",
        type=int,
        default=4,
        required=False,
        help="""Maximum number of threads to use for parallel commit generation.
        Default is 4. Higher values may speed up execution but could cause issues
        with git operations. Recommended range: 2-8.""",
    )
    return parser.parse_args(argsval)


if __name__ == "__main__":
    main()

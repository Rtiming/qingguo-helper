"""刷新上游分支，列出待评估改动，并按给定提交选择性接收。"""

import argparse
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def git(*arguments, check=True):
    result = subprocess.run(
        ['git', '-C', str(ROOT), *arguments],
        text=True, encoding='utf-8', errors='replace', capture_output=True)
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result


def upstream_refs():
    refs = git('for-each-ref', '--format=%(refname)',
               'refs/remotes/upstream/').stdout.splitlines()
    return [ref for ref in refs if not ref.endswith('/HEAD')]


def check_updates(offline=False):
    if not offline:
        git('fetch', '--prune', 'upstream')
    branches = []
    for ref in upstream_refs():
        changes = git('log', '--right-only', '--cherry-pick',
                      '--format=%H%x09%s', 'HEAD...' + ref, '--').stdout
        commits = []
        for line in changes.splitlines():
            commit, subject = line.split('\t', 1)
            commits.append({'commit': commit, 'subject': subject})
        branches.append({
            'branch': ref[len('refs/remotes/upstream/'):],
            'head': git('rev-parse', ref).stdout.strip(),
            'pending': commits,
        })
    return {
        'fetched': not offline,
        'local_branch': git('branch', '--show-current').stdout.strip(),
        'local_head': git('rev-parse', 'HEAD').stdout.strip(),
        'upstream_branches': branches,
    }


def accept_commits(commits, mainline=None):
    if git('status', '--porcelain').stdout.strip():
        raise RuntimeError('请先提交或处理当前工作区改动，再接收上游提交。')
    git('symbolic-ref', '--quiet', 'HEAD')
    git('fetch', '--prune', 'upstream')
    selected = []
    skipped = []
    for value in commits:
        commit = git('rev-parse', '--verify', '--end-of-options',
                     value + '^{commit}').stdout.strip()
        refs = git('for-each-ref', '--format=%(refname)',
                   '--contains=' + commit, 'refs/remotes/upstream/').stdout
        if not refs.strip():
            raise RuntimeError('所选提交不属于已获取的upstream分支。')
        if commit in selected:
            continue
        ancestor = git('merge-base', '--is-ancestor', commit, 'HEAD', check=False)
        if ancestor.returncode not in (0, 1):
            raise RuntimeError(ancestor.stderr.strip())
        equivalent = git('cherry', 'HEAD', commit).stdout.splitlines()
        if ancestor.returncode == 0 or '- ' + commit in equivalent:
            skipped.append(commit)
            continue
        parents = git('show', '-s', '--format=%P', commit).stdout.split()
        if len(parents) > 1 and mainline is None:
            raise RuntimeError('合并提交需要指定--mainline父提交编号。')
        selected.append(commit)
    if selected:
        arguments = ['cherry-pick', '-x']
        if mainline is not None:
            arguments.extend(['--mainline', str(mainline)])
        result = git(*arguments, *selected, check=False)
        if result.returncode:
            raise RuntimeError(
                result.stderr.strip() + '\n请查看git status，解决后运行'
                'git cherry-pick --continue，或用git cherry-pick --abort撤回本次接收。')
    return {'accepted': selected, 'already_present': skipped,
            'local_head': git('rev-parse', 'HEAD').stdout.strip()}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    check = commands.add_parser('check', help='获取各上游分支并列出待评估提交')
    check.add_argument('--offline', action='store_true', help='读取本机已有远程记录')
    accept = commands.add_parser('accept', help='按给定顺序接收指定上游提交')
    accept.add_argument('commits', nargs='+')
    accept.add_argument('--mainline', type=int)
    args = parser.parse_args()
    try:
        if args.action == 'check':
            result = check_updates(args.offline)
        else:
            result = accept_commits(args.commits, args.mainline)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

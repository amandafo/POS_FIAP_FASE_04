#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
python3 scripts/local/prepare.py
# A disposable index snapshots tracked and new nonignored files, without altering
# the working branch, staging area, or publishing to any external remote.
export GIT_INDEX_FILE="$ROOT/.local/snapshot.index"
git read-tree HEAD
git add -A
tree=$(git write-tree)
parent=()
if git show-ref --verify --quiet refs/heads/local-gitops; then
  previous=$(git rev-parse refs/heads/local-gitops)
  if [[ $(git rev-parse "$previous^{tree}") == "$tree" ]]; then
    revision=$previous
  else
    parent=(-p "$previous")
  fi
fi
if [[ -z ${revision:-} ]]; then
  revision=$(printf 'Snapshot local da fase 4\n' | git -c user.name='ToggleMaster local' -c user.email='local@togglemaster.invalid' commit-tree "$tree" "${parent[@]}")
  git update-ref refs/heads/local-gitops "$revision"
fi
if [[ ! -d .local/git/fase04.git ]]; then git init --bare --initial-branch=main .local/git/fase04.git >/dev/null; fi
git push --quiet "$ROOT/.local/git/fase04.git" "$revision:refs/heads/main"
git --git-dir=.local/git/fase04.git update-server-info
chmod -R a+rX .local/git
printf 'Snapshot GitOps local: %s\n' "$revision"

#!/usr/bin/env bash
# Real local Git transitions, stubbed Compose and no remote access.
set -euo pipefail
source <(sed '$d' setup)
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
cd "$sandbox"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
git init -q -b main
git config user.name test
git config user.email test@localhost
echo 'VERSION = "1.0.0"' >version.py
git add version.py
git commit -qm old
old=$(git rev-parse HEAD)
echo 'VERSION = "2.0.0"' >version.py
git commit -qam new
expected_commit=$(git rev-parse HEAD)
export LIGHTNET_PROGRESS=$sandbox/events
echo unchanged >database
echo private >.env
check_checkout() { :; }
check_project() { :; }
snapshot() { cp database backup; }
latest() { git merge -q --ff-only "$expected_commit"; }
load_images() { stage engines; stage download; stage verify; stage install; }
dc() {
    if [[ $1 == up ]]; then
        git rev-parse HEAD >>attempts
        if [[ $scenario == start && $(git rev-parse HEAD) != "$old" ]]; then return 1; fi
    elif [[ $1 == exec && $* == *VERSION* ]]; then
        if [[ $scenario == version ]]; then echo wrong; else echo 2.0.0; fi
    fi
}
for scenario in start version success; do
    git reset -q --keep "$old"
    : >events
    : >attempts
    set +e
    (set -e; manage <<<1)
    rc=$?
    set -e
    cmp database backup
    [[ $(cat .env) == private ]]
    if [[ $scenario == success ]]; then
        [[ $rc == 0 && $(git rev-parse HEAD) == "$expected_commit" && $(tail -1 events) == health ]]
    else
        [[ $rc != 0 && $(git rev-parse HEAD) == "$old" && $(tail -1 attempts) == "$old" && $(tail -1 events) == restored ]]
    fi
done
echo 'Update and rollback checks passed'

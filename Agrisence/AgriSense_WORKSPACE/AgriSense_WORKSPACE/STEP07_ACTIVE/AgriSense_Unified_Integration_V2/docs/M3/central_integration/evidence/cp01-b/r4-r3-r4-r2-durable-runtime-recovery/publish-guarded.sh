#!/usr/bin/env bash
# Guarded publication for the CP01-B R4-R3-R4-R2 lane.
#
# Every push from this lane goes through here.  The destination is bound once, as
# an exact literal, and compared with `=` (string equality) before and after --
# never by prefix, abbreviation or similar spelling.  This exists because a
# two-character typo in a raw `git push` refspec once published one commit to the
# similarly-named unauthorized branch `arena/b7904c38-agrisense`.
set -Eeuo pipefail

AUTHORIZED_REF='refs/heads/arena/b7904c38-agrisence'
UNAUTHORIZED_REF='refs/heads/arena/b7904c38-agrisense'
EXPECTED_ORIGIN='https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git'

REPO=${REPO:-$(git rev-parse --show-toplevel)}
cd "$REPO"

die() { printf 'PUBLICATION_REJECTED: %s\n' "$1" >&2; exit 9; }

# 1. Destination must be the exact authorized literal.
TARGET=${1:-}
[ "$TARGET" = "$AUTHORIZED_REF" ] || die "destination ${TARGET:-<empty>} != $AUTHORIZED_REF"
[ "${#TARGET}" -eq "${#AUTHORIZED_REF}" ] || die "destination length mismatch"
case "$TARGET" in *agrisense) die "destination contains the unauthorized spelling";; esac

# 2. Origin must be the exact expected URL.
ORIGIN=$(git remote get-url origin)
[ "$ORIGIN" = "$EXPECTED_ORIGIN" ] || die "origin $ORIGIN != $EXPECTED_ORIGIN"

# 3. Branch and cleanliness.
BRANCH=$(git branch --show-current)
[ "$BRANCH" = 'arena/b7904c38-agrisence' ] || die "branch $BRANCH is not the authorized branch"
DIRTY=$(git status --porcelain=v1 -uall)
[ -z "$DIRTY" ] || die "worktree is dirty; commit screened evidence first"

HEAD=$(git rev-parse HEAD)
TREE=$(git rev-parse 'HEAD^{tree}')

# 4. The unauthorized reference must be left alone; record it, never touch it.
UNAUTH_BEFORE=$(git ls-remote origin "$UNAUTHORIZED_REF" | cut -f1 || true)

# 5. Fast-forward only: the remote must be an ancestor of HEAD, or absent.
REMOTE_HEAD=$(git ls-remote origin "$AUTHORIZED_REF" | cut -f1)
if [ -n "$REMOTE_HEAD" ]; then
  if [ "$REMOTE_HEAD" != "$HEAD" ]; then
    git merge-base --is-ancestor "$REMOTE_HEAD" "$HEAD" \
      || die "remote head $REMOTE_HEAD is not an ancestor of $HEAD (would need force)"
  fi
fi

# 6. Publish, non-force, exact refspec.
git push origin "HEAD:$TARGET"

# 7. Verify the actual remote result by exact string comparison.
AFTER_HEAD=$(git ls-remote --heads origin "$AUTHORIZED_REF" | cut -f1)
AFTER_REF=$(git ls-remote --heads origin "$AUTHORIZED_REF" | cut -f2)
[ "$AFTER_REF" = "$AUTHORIZED_REF" ] || die "remote advertises $AFTER_REF, not the exact authorized ref"
[ "$AFTER_HEAD" = "$HEAD" ] || die "remote head $AFTER_HEAD != published $HEAD"

UNAUTH_AFTER=$(git ls-remote origin "$UNAUTHORIZED_REF" | cut -f1 || true)
[ "$UNAUTH_AFTER" = "$UNAUTH_BEFORE" ] || die "unauthorized reference changed during publication"

cat <<EOF
PUBLICATION=PASS
destination=$TARGET
head=$HEAD
tree=$TREE
remote_head=$AFTER_HEAD
unauthorized_ref_unchanged=$UNAUTH_AFTER
EOF

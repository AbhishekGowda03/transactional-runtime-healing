#!/usr/bin/env bash
# Host side, no HealGuard code. Copies the scrapy source of the task out of OUR image into the
# folder layout HealGuard's analysis expects (instead of running their prepare_dataset.py).
# usage: prepare_source.sh <work dir, e.g. ~/hg_work>
set -euo pipefail
W="${1:?work dir}"
COMMIT=12a26755ae601c9b3244a4a6b55d0e880fc21864
IMAGE="namanjain12/scrapy_final:${COMMIT}"
D="$W/raw/scrapy___base-${COMMIT:0:12}___src-pilot0001"
rm -rf "$D"
mkdir -p "$D/repo" "$W/results"
c=$(docker create "$IMAGE" true)
docker cp "$c:/testbed/." "$D/repo"
docker rm "$c" >/dev/null
rm -rf "$D/repo/.venv"                     # our test environment, not the project source
head=$(git -C "$D/repo" rev-parse HEAD)
# The image's HEAD can be a later builder commit; what matters is that this is the source our run executed.
if [ "$head" = "$COMMIT" ]; then st=verified_modified; else st=commit_mismatch_modified; fi
printf '{"repository":"scrapy","expected_commit":"%s","verified_commit":"%s","source_status":"%s","source_id":"pilot0001","source_path":"repo","docker_image":"%s","docker_workdir":"/testbed"}\n' \
  "$COMMIT" "$head" "$st" "$IMAGE" > "$D/metadata.json"
echo "source ready: $D ($(find "$D/repo" -name '*.py' | wc -l) python files, $st)"

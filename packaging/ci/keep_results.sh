#!/bin/bash
# Puts the folder "results" (timings and pictures of test runs, nothing personal) on the branch "try-results".   GH_TOKEN needed
[ -d results ] || exit 0
name="${GITHUB_REF_NAME//\//-}-$SHORT-$GITHUB_RUN_NUMBER"
url="https://x-access-token:$GH_TOKEN@github.com/$GITHUB_REPOSITORY"
git config --global user.name "Roxxe tests"; git config --global user.email "tests@roxxe.invalid"
for i in 1 2 3 4; do
  rm -rf keep; git clone -q --depth 1 --branch try-results "$url" keep 2>/dev/null || { git init -q -b try-results keep; git -C keep remote add origin "$url"; }
  mkdir -p "keep/$name"; cp -r results/* "keep/$name/"
  (cd keep && git add -A && git commit -q -m "$name $RUNNER_OS" && git push -q origin try-results) && exit 0
  sleep $((i * 7))
done
exit 1

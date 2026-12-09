#!/bin/bash
set -e

hdfs dfs -mkdir -p /articles

declare -A uploaded
while read -r path; do
    uploaded["$(basename "$path")"]=1
done < <(hdfs dfs -ls /articles | awk '{print $NF}')

batch=()
for source in /data/articles/article*; do
    name="$(basename "$source")"
    if [[ -z "${uploaded[$name]:-}" ]]; then
        batch+=("$source")
        if (( ${#batch[@]} >= 200 )); then
            hdfs dfs -put "${batch[@]}" /articles/
            batch=()
        fi
    fi
done

if (( ${#batch[@]} )); then
    hdfs dfs -put "${batch[@]}" /articles/
fi

hdfs dfs -count /articles

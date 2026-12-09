"""Minimal WebHDFS client used by the media endpoint."""

import os
import urllib.parse
import urllib.request

HDFS_WEBHDFS_URL = os.getenv(
    "HDFS_WEBHDFS_URL", "http://namenode:9870/webhdfs/v1"
).rstrip("/")


def open_hdfs(path):
    clean = path.lstrip("/")
    url = (
        f"{HDFS_WEBHDFS_URL}/"
        f"{urllib.parse.quote(clean, safe='/')}?op=OPEN"
    )
    return urllib.request.urlopen(url, timeout=30)

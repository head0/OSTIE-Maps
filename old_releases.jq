# From `gh release list --json tagName,publishedAt`: the tags to delete.
sort_by(.createdAt) | reverse | .[2:] | .[].tagName

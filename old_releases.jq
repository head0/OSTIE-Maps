# From `gh release list --json tagName,publishedAt`: the tags to delete.
sort_by(.publishedAt) | reverse | .[2:] | .[].tagName

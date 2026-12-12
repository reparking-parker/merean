$env:WRANGLER_HIDE_BANNER = "true"
$root = Join-Path $env:USERPROFILE "Desktop\merean-books"
$done = 0
Get-ChildItem $root -Recurse -File -Filter *.pdf | ForEach-Object {
    $rel = $_.FullName.Substring($root.Length + 1).Replace('\', '/')
    npx wrangler r2 object put "merean-books/$rel" --file $_.FullName --content-type application/pdf --cache-control "public, max-age=31536000, immutable" --remote *> $null
    $done++
    if ($done % 25 -eq 0) { Write-Output "$done" }
}
Write-Output "uploaded $done"

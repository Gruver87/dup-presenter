$secure = Read-Host -Prompt 'Paste FAL_KEY (paste then Enter)' -AsSecureString
$BSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($BSTR) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($BSTR) | Out-Null }
$key = $key.Trim().Trim([char]0xFEFF)
if ($key.StartsWith('Key ')) { $key = $key.Substring(4).Trim() }
if ($key.Length -lt 20 -or $key -match '[^\x00-\x7F]') { Write-Host "BAD KEY len=$($key.Length) ascii=$(-not ($key -match '[^\x00-\x7F]')) — нужен длинный ASCII ключ с fal.ai" -ForegroundColor Red; return }
[Environment]::SetEnvironmentVariable('FAL_KEY', $key, 'User')
$env:FAL_KEY = $key
Write-Host "OK len=$($key.Length) ascii=True" -ForegroundColor Green
python scripts/skeleton_cinema_director.py --from-plan --gen fal --tier previs

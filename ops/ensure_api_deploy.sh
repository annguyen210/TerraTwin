#!/usr/bin/env bash
# Bảo đảm backend Render chạy đúng commit mới nhất của main — xem .github/workflows/deploy-api.yml (5/12/2026).
# Cần: SHA (commit vừa qua CI), API (gốc backend), GH_TOKEN; tuỳ chọn HOOK (Deploy Hook của Render, KHÔNG in ra).
set -uo pipefail
R="${GITHUB_REPOSITORY:-annguyen210/TerraTwin}"

# Chỉ commit mới nhất của main mới cần lên — commit cũ hơn thì lượt của commit mới lo.
HEAD_MAIN=$(gh api "repos/$R/commits/main" --jq .sha)
if [ -z "$HEAD_MAIN" ]; then echo "::error::không đọc được đầu nhánh main qua GitHub API"; exit 1; fi
if [ "$HEAD_MAIN" != "$SHA" ]; then echo "main đã sang $HEAD_MAIN — bỏ qua $SHA"; exit 0; fi

# Cả CI lẫn E2E của commit này phải đạt; lượt kia chưa xong thì lượt workflow_run của nó sẽ gọi lại.
# Hai lượt có thể cùng thấy "đủ điều kiện" — KHÔNG lọc trùng (4d1eeca lọc theo "đã có lượt chạy xong" thì lượt thoát sớm
# cũng bị đếm → lượt thật bị bỏ; lọc theo mốc thời gian thì có thể cả hai cùng bỏ → im lặng). concurrency xếp hàng nối
# tiếp: lượt sau thấy backend đã đúng bản thì thoát ngay; lượt đầu thất bại thì lượt sau là một lần thử lại.
for wf in ci.yml e2e-local.yml; do
  st=$(gh api "repos/$R/actions/workflows/$wf/runs?head_sha=$SHA&event=push&per_page=1" \
       --jq '.workflow_runs[0] | "\(.status) \(.conclusion)"')
  if [ "$st" != "completed success" ]; then echo "$wf của $SHA: '$st' — chưa đủ điều kiện"; exit 0; fi
done

deployed() { curl -fsS --max-time 90 "$API/api/version" 2>/dev/null | jq -r '.commit // empty' 2>/dev/null; }

CUR=$(deployed)
echo "backend đang chạy: ${CUR:-không rõ (bản trước khi có /api/version, hoặc máy chủ không trả lời)}"
if [ "$CUR" = "$SHA" ]; then echo "đã đúng bản $SHA"; exit 0; fi
if [ -n "$CUR" ] && git cat-file -e "$CUR^{commit}" 2>/dev/null && git merge-base --is-ancestor "$CUR" "$SHA" \
   && git diff --quiet "$CUR" "$SHA" -- backend render.yaml; then
  echo "từ $CUR đến $SHA không đổi backend/ hay render.yaml — không cần triển khai"; exit 0
fi

wait_for() {  # $1 = số giây tối đa chờ backend trả đúng SHA
  local end=$(( $(date +%s) + $1 ))
  while [ "$(date +%s)" -lt "$end" ]; do
    [ "$(deployed)" = "$SHA" ] && return 0
    sleep 30
  done
  return 1
}

echo "chờ Render tự triển khai $SHA (tối đa 6 phút)…"
if wait_for 360; then echo "Render đã tự triển khai $SHA"; exit 0; fi

if [ -z "${HOOK:-}" ]; then
  echo "::error::Backend vẫn chạy ${CUR:-bản cũ}, chưa lên $SHA sau 6 phút — Render bỏ sót lượt tự triển khai. Vào Render → terratwin-api → Manual Deploy → Deploy latest commit; hoặc chép Deploy Hook (Render → terratwin-api → Settings → Deploy Hook) vào secret RENDER_API_DEPLOY_HOOK của repo để workflow này tự gọi."
  exit 1
fi

# Không gắn ref: SHA đã được kiểm là đầu main, nên "commit mới nhất" chính là SHA.
echo "Render chưa tự triển khai — gọi Deploy Hook"
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 60 -X POST "$HOOK")
case "$code" in 2??) ;; *) echo "::error::Deploy Hook trả HTTP $code"; exit 1 ;; esac
echo "chờ bản mới lên (tối đa 10 phút)…"
if wait_for 600; then echo "đã lên $SHA qua Deploy Hook"; exit 0; fi
echo "::error::Đã gọi Deploy Hook nhưng sau 10 phút backend vẫn chạy '$(deployed)' — xem Render → terratwin-api → Events/Logs."
exit 1

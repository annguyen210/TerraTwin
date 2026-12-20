# Diễn tập khôi phục — so số hàng từng bảng: gốc SAU sao lưu (tệp chính), gốc TRƯỚC (-v B), bản khôi phục (-v R).
# -v X = các bảng chỉ sao lưu CẤU TRÚC (backup.sh TERRATWIN_BACKUP_EXCLUDE_DATA, mặc định kv_cache): phải có và RỖNG.
  BEGIN { while ((getline l < B) > 0) { split(l, a, "\t"); b[a[1]] = a[2] }
          while ((getline l < R) > 0) { split(l, a, "\t"); r[a[1]] = a[2] }
          n = split(X, xs, " "); for (i = 1; i <= n; i++) if (xs[i] != "") ex[xs[i]] = 1 }
  { t = $1; aft = $2 + 0; tables++
    if (!(t in r)) { print "[drill] ❌ thiếu bảng " t " trong bản khôi phục"; bad++; next }
    got = r[t] + 0
    if (t in ex) {
      if (got != 0) { print "[drill] ❌ " t ": lẽ ra chỉ sao lưu cấu trúc mà bản khôi phục có " got " hàng"; bad++ }
      else { structural++ }
      next }
    rows += aft
    bef = (t in b) ? b[t] + 0 : aft
    lo = (bef < aft) ? bef : aft; hi = (bef < aft) ? aft : bef
    if (got < lo || got > hi) { print "[drill] ❌ " t ": khôi phục " got ", gốc trước/sau sao lưu " bef "/" aft; bad++ }
    else if (lo != hi) { moving++ } }
  END { printf "[drill] %d bảng, %d hàng ở gốc; %d bảng đang ghi trong lúc sao lưu (chấp nhận trong khoảng trước–sau)", tables, rows, moving
        if (structural) printf "; %d bảng nhớ đệm chỉ sao lưu cấu trúc (rỗng sau khôi phục — đúng)", structural
        printf "\n"
        exit (bad > 0) }

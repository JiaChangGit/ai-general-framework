#!/bin/bash
# 由你自己執行：把檢查過的 commit 合併並推上去。填好最下面的清單，存成自己的檔再跑。
#   bash 這個檔案 --show   只列出會做什麼，不動任何東西
#   bash 這個檔案          真的做
# 每一項先核對分支就是檢查過的那個 commit；不是就跳過，不會硬做。只做快轉合併，不會強制推送。
# 可以重跑：已經合併的不會再合併一次。有一項沒做成，後面的照樣做，最後列出來。
set -u
show=no; [ "${1:-}" = "--show" ] && show=yes
finished=(); skipped=(); landed=()

run() {
  if [ "$show" = yes ]; then printf '    會執行：'; printf '%q ' "$@"; printf '\n'; return 0; fi
  "$@"
}
skip() { echo "    $2"; skipped+=("$1：$2"); return 1; }

# 分支就是檢查過的 commit 嗎
checked() {  # 名稱 資料夾 分支 commit
  local now; now=$(git -C "$2" rev-parse --verify --quiet "refs/heads/$3") || { skip "$1" "找不到分支 $3"; return 1; }
  [ "${now#"$4"}" != "$now" ] || skip "$1" "分支 $3 現在是 ${now:0:7}，不是檢查過的 $4"
}

# 只推檢查過的那一個 commit：主要分支上之後又多了別的 commit，也不會跟著出去
push_one() {  # 名稱 資料夾 commit 遠端分支
  if git -C "$2" merge-base --is-ancestor "$3" "refs/remotes/origin/$4" 2>/dev/null; then echo "    之前已經推送過"; return 0; fi
  run git -C "$2" push origin "$3:refs/heads/$4"
}

# 合併到資料夾裡的主要分支；第六個參數是 push 才推送
land() {  # 名稱 資料夾 分支 檢查過的commit 主要分支 [push]
  echo; echo "== $1"
  checked "$1" "$2" "$3" "$4" || return 1
  [ "$(git -C "$2" branch --show-current)" = "$5" ] || { skip "$1" "這個資料夾不在 $5"; return 1; }
  local commit; commit=$(git -C "$2" rev-parse "refs/heads/$3")
  if git -C "$2" merge-base --is-ancestor "$commit" "refs/heads/$5"; then echo "    之前已經合併過"
  else run git -C "$2" merge --ff-only "$commit" || { skip "$1" "合併沒有成功，沒有推送"; return 1; }; fi
  if [ "${6:-}" = push ]; then push_one "$1" "$2" "$commit" "$5" || { skip "$1" "合併了，推送沒有成功"; return 1; }; fi
  finished+=("$1"); landed+=("$1")
}

# 不合併，直接把一個分支的那個 commit 推成遠端的另一個分支
send() {  # 名稱 資料夾 分支 檢查過的commit 遠端分支
  echo; echo "== $1"
  checked "$1" "$2" "$3" "$4" || return 1
  push_one "$1" "$2" "$(git -C "$2" rev-parse "refs/heads/$3")" "$5" || { skip "$1" "推送沒有成功"; return 1; }
  finished+=("$1"); landed+=("$1")
}

# 前面那一項做成了，才執行後面的命令
after() {  # 前一項的名稱 名稱 命令...
  local before=$1 name=$2; shift 2
  echo; echo "== $name"
  [[ " ${landed[*]/%/$'\n'} " == *" $before"$'\n'* ]] || { skip "$name" "「$before」沒有做成，先不做"; return 1; }
  run "$@" || { skip "$name" "沒有成功"; return 1; }
  finished+=("$name")
}

summary() {
  echo; [ "$show" = yes ] && echo "以上只是列出來，什麼都沒有動。"
  [ ${#finished[@]} -gt 0 ] && { [ "$show" = yes ] && echo "可以做：" || echo "做好了："; printf '  %s\n' "${finished[@]}"; }
  [ ${#skipped[@]} -gt 0 ] && { echo "沒有做："; printf '  %s\n' "${skipped[@]}"; return 1; }
  return 0
}

# ---- 清單：一行一項，照順序做 ----
# land  "我的專案"  /home/me/src/project  fix-login  1a2b3c4  main  push
# send  "公開版"    /home/me/src/public   release-3  5d6e7f8  main
# after "我的專案"  "更新設定"  python3 /home/me/src/project/tools/update.py
summary

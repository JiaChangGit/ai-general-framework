slug: example
number: 1
title: 櫃台一次只能收一件，包裹怎麼不弄丟
title-en: How parcels do not get lost at a busy counter

--- before
這一頁示範格式。讀完之後，你可以說出寄件人什麼時候可以交下一件。

--- story
早上九點，三個人同時帶著包裹到櫃台。櫃台後面的架子只放得下兩件，第三件要等架子空出來。

```draw 760 170 | 寄件人把包裹交給櫃台，櫃台放上架子，架子有空位才通知寄件人
box a 20 40 180 64 "1 寄件人\n手上有包裹" soft
box b 290 40 180 64 "2 櫃台\n看架子有沒有空位" accent
box c 560 40 180 64 "3 架子\n放得下兩件"
line 200 72 288 72 arrow
line 470 72 558 72 arrow
line 650 104 650 140 110 140 110 106 arrow dash muted
text 380 160 "有空位了，可以交下一件" middle muted
caption 圖 1：包裹往右走，空位的通知往左走。沒有通知，寄件人就先等。
```

=== 先看架子，再交包裹
圖 1 的重點是順序：寄件人先知道有空位，才交出包裹。**先通知、後交件，架子就不會滿出來。**

| 架子上 | 寄件人可以做什麼 |
|---|---|
| 還有空位 | 交下一件 |
| 已經放滿 | 等通知 |

@ R §2.1 3 | 什麼時候可以交下一件 | the sender shall wait until space is available

--- confuse
架子滿了，包裹會被退回 | 寄件人沒收到通知，根本不會交出來

--- check
第三個人為什麼要等？ | 架子只放得下兩件，還沒有空位的通知。

--- next
下一章看通知弄丟的時候怎麼辦。

--- en
A sender hands over a parcel only after the counter has said that there is space. That order keeps the shelf from overflowing.

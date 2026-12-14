"""
版本：20261214-BUGFIX-HIDDEN-SHEET-TABS
更新內容：新增此檔案。修正下載的 Excel 點到「信用卡補差額」「餐費核銷明細」分頁後，
底部分頁標籤整排消失、無法再切換分頁的問題。

根因：11 月範本這兩頁有凍結窗格，而且範本是開著兩個視窗時存檔的。LibreOffice 轉出時
保留了窗格位置（PANE 記錄：凍結時 x/y 的意義是「欄數/列數」），卻丟掉 WINDOW2 的
凍結旗標。沒有旗標時，Excel 把同一組 x/y 當成「分割線位置（單位 twips）」，於是變成
寬度只有幾 twips 的分割視窗，分頁列放在左窗格下方，被擠到完全看不見。

做法：只把遺失的凍結旗標補回去（原地改 2 個位元，不動任何儲存格、公式或檔案長度）。
判斷條件是「沒有凍結旗標、但分割位置小於 100 twips（5pt）」——真正由使用者拉出來的
分割線不可能這麼窄。
"""
import io
import struct

import olefile

_BOF = 0x0809
_WINDOW2 = 0x023E
_PANE = 0x0041
_FROZEN = 0x0008
_FROZEN_NO_SPLIT = 0x0100
_DEGENERATE_SPLIT_TWIPS = 100


def restore_frozen_panes(xls_bytes: bytes) -> bytes:
    """回傳補回凍結窗格旗標後的 .xls bytes；沒有需要修的分頁就原樣回傳。"""
    buffer = io.BytesIO(xls_bytes)
    ole = olefile.OleFileIO(buffer)
    try:
        data = bytearray(ole.openstream("Workbook").read())
        changed = False
        window2_body = None  # 目前分頁的 WINDOW2 內容起點（BIFF8 裡 PANE 排在它後面）
        offset = 0
        while offset + 4 <= len(data):
            record_type, length = struct.unpack_from("<HH", data, offset)
            body = offset + 4
            if record_type == _BOF:
                window2_body = None
            elif record_type == _WINDOW2:
                window2_body = body
            elif record_type == _PANE and window2_body is not None:
                x, y = struct.unpack_from("<HH", data, body)
                (options,) = struct.unpack_from("<H", data, window2_body)
                if (
                    not options & _FROZEN
                    and (x or y)
                    and x < _DEGENERATE_SPLIT_TWIPS
                    and y < _DEGENERATE_SPLIT_TWIPS
                ):
                    struct.pack_into("<H", data, window2_body, options | _FROZEN | _FROZEN_NO_SPLIT)
                    changed = True
            offset = body + length

        if not changed:
            return xls_bytes
        ole.write_stream("Workbook", bytes(data))
        return buffer.getvalue()
    finally:
        ole.close()

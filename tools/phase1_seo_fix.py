#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 1 Batch SEO & Navigation Fix Script for yehsheng.com
Strictly uses string/regex replacements to preserve original HTML formatting,
indentation, and attribute order (NO BeautifulSoup / DOM re-serialization).

Usage:
  python tools/phase1_seo_fix.py --dry-run
  python tools/phase1_seo_fix.py --apply
"""

import argparse
import glob
import os
import re
import stat
import sys


LANG_DIRS = ['', 'zh/', 'zh-cn/', 'de/', 'jp/']


def get_target_files():
    files = []
    for prefix in LANG_DIRS:
        for path in sorted(glob.glob(f'{prefix}*.html')):
            files.append(path.replace('\\', '/'))
    return files


def detect_newline(text):
    return '\r\n' if '\r\n' in text else '\n'


def task1_copyright_year(text, filepath):
    """
    Task 1: Replace hardcoded 2024 copyright year in footer with 2026.
    Matches patterns like:
      © 2024 Yeh Sheng Powder Parts Ind. Co. Ltd. ...
      © 2024 冶聖工業股份有限公司 ...
      © 2024 冶圣工业股份有限公司 ...
    """
    pattern = re.compile(r'(©\s*)2024(\s+(?:Yeh Sheng|冶聖|冶圣))')
    new_text, count = pattern.subn(r'\g<1>2026\g<2>', text)
    if count == 0:
        return text, 0, '頁面無頁尾（知識庫子頁無 <footer>）或無 © 2024'
    return new_text, count, None


def verify_hreflang_tags(text, filepath):
    """
    Verify hreflang tags in text:
    1. Exactly 6 hreflang tags
    2. Every hreflang URL filename matches filepath's filename
    3. x-default points to English version
    Returns (is_valid, reason_if_invalid)
    """
    tags = re.findall(r'<link\b[^>]*\bhreflang=["\'][^"\']+["\'][^>]*>', text)
    if len(tags) != 6:
        return False, f'hreflang 數量為 {len(tags)}（應為 6）'

    parsed = {}
    for tag in tags:
        m_lang = re.search(r'hreflang=["\']([^"\']+)["\']', tag)
        m_href = re.search(r'href=["\']([^"\']+)["\']', tag)
        if not m_lang or not m_href:
            return False, f'標籤格式異常: {tag}'
        hl = m_lang.group(1)
        hr = m_href.group(1)
        if hl in parsed:
            return False, f'重複的 hreflang="{hl}"'
        parsed[hl] = hr

    base = os.path.basename(filepath)
    expected_suffix = '' if base == 'index.html' else base
    expected = {
        'en': f'https://yehsheng.com/{expected_suffix}',
        'zh-Hant': f'https://yehsheng.com/zh/{expected_suffix}',
        'zh-Hans': f'https://yehsheng.com/zh-cn/{expected_suffix}',
        'de': f'https://yehsheng.com/de/{expected_suffix}',
        'ja': f'https://yehsheng.com/jp/{expected_suffix}',
        'x-default': f'https://yehsheng.com/{expected_suffix}',
    }

    for k, exp_url in expected.items():
        if k not in parsed:
            return False, f'缺少 hreflang="{k}"'
        if parsed[k] != exp_url:
            return False, f'hreflang="{k}" URL 不符（實際: {parsed[k]}，預期: {exp_url}）'

    return True, None


def task2_dedup_hreflang(text, filepath):
    """
    Task 2: Remove the duplicate second block of 6 hreflang tags in <head>.
    """
    tags = re.findall(r'<link\b[^>]*\bhreflang=["\'][^"\']+["\'][^>]*>', text)
    if len(tags) == 6:
        return text, 0, '原本即為 6 個 hreflang（無重複）'
    if len(tags) != 12:
        return text, 0, f'原始 hreflang 數量為 {len(tags)}（非 12 個，不自動修改）'

    # Find consecutive blocks of hreflang <link> lines
    block_pattern = re.compile(
        r'(?:[ \t]*<link\b[^>]*\bhreflang=["\'][^"\']+["\'][^>]*>[ \t]*\r?\n){6}'
    )
    blocks = list(block_pattern.finditer(text))
    if len(blocks) == 2:
        # Remove the second block of 6 hreflang lines
        second = blocks[1]
        new_text = text[:second.start()] + text[second.end():]
        return new_text, 1, None
    elif len(blocks) == 1:
        # Check if 12 consecutive lines in a single block
        block12_pattern = re.compile(
            r'((?:[ \t]*<link\b[^>]*\bhreflang=["\'][^"\']+["\'][^>]*>[ \t]*\r?\n){6})'
            r'(?:[ \t]*<link\b[^>]*\bhreflang=["\'][^"\']+["\'][^>]*>[ \t]*\r?\n){6}'
        )
        new_text, count = block12_pattern.subn(r'\1', text, count=1)
        if count == 1:
            return new_text, 1, None

    return text, 0, '無法匹配標準 6+6 區塊結構'


def task3_mobile_lang_links(text, filepath):
    """
    Task 3: Fix mobile menu (#mobileMenu) language switcher links so they point
    to the same inner page across all 5 languages, matching the desktop relative
    path style:
      - Root pages (e.g. products.html):
          products.html, zh/products.html, zh-cn/products.html, de/products.html, jp/products.html
      - Subdirectory pages (e.g. de/products.html):
          ../products.html, ../zh/products.html, ../zh-cn/products.html, ../de/products.html, ../jp/products.html
    """
    base = os.path.basename(filepath)
    is_sub = '/' in filepath
    prefix = '../' if is_sub else ''

    expected_links = [
        f'{prefix}{base}',
        f'{prefix}zh/{base}',
        f'{prefix}zh-cn/{base}',
        f'{prefix}de/{base}',
        f'{prefix}jp/{base}',
    ]

    # Locate the mobile language grid inside #mobileMenu
    idx_mob = text.find('id="mobileMenu"')
    if idx_mob == -1:
        return text, 0, '找不到 #mobileMenu'

    nav_end = text.find('</nav>', idx_mob)
    if nav_end == -1:
        return text, 0, '找不到 </nav>'

    mob_slice = text[idx_mob:nav_end]
    grid_pattern = re.compile(
        r'(<div style="border-top:\s*2px\s+solid\s+#C5A059[^"]*">\s*'
        r'<div[^>]*>.*?</div>\s*'
        r'<div style="display:\s*grid;\s*grid-template-columns:\s*1fr\s*1fr;\s*gap:\s*8px;">)'
        r'(.*?)'
        r'(</div>\s*</div>)',
        re.DOTALL
    )
    m = grid_pattern.search(mob_slice)
    if not m:
        return text, 0, '找不到 #mobileMenu 底部語系區塊'

    inner_html = m.group(2)
    current_hrefs = re.findall(r'href="([^"]+)"', inner_html)
    if len(current_hrefs) != 5:
        return text, 0, f'語系連結數量為 {len(current_hrefs)}（應為 5）'

    if current_hrefs == expected_links:
        return text, 0, '原本即已指向對應內頁（無需修改）'

    # Replace the 5 href attributes in order within inner_html
    link_idx = [0]

    def repl_href(match):
        new_href = expected_links[link_idx[0]]
        link_idx[0] += 1
        return f'href="{new_href}"'

    new_inner = re.sub(r'href="[^"]+"', repl_href, inner_html, count=5)
    new_mob_slice = mob_slice[:m.start(2)] + new_inner + mob_slice[m.end(2):]
    new_text = text[:idx_mob] + new_mob_slice + text[nav_end:]
    return new_text, 1, None


def task4_contact_og_tags(text, filepath):
    """
    Task 4: Add og:title, og:description, og:image, og:url, og:type to contact.html
    across all 5 languages, matching products.html's exact placement & format.
    """
    if os.path.basename(filepath) != 'contact.html':
        return text, 0, '非 contact.html（不屬於任務 4 範圍）'

    if 'property="og:title"' in text:
        return text, 0, '已存在 og:title 標籤'

    m_title = re.search(r'<title>(.*?)</title>', text, re.DOTALL)
    m_desc = re.search(r'<meta\s+content="([^"]*)"\s+name="description"\s*/>', text)
    m_canon = re.search(r'<link\s+href="([^"]*)"\s+rel="canonical"\s*/?>', text)

    if not (m_title and m_desc and m_canon):
        return text, 0, '缺少 title、description 或 canonical'

    title_val = m_title.group(1).strip()
    desc_val = m_desc.group(1).strip()
    canon_val = m_canon.group(1).strip()
    nl = detect_newline(text)

    og_block = (
        f'{nl}<meta content="{title_val}" property="og:title"/>'
        f'{nl}<meta content="{desc_val}" property="og:description"/>'
        f'{nl}<meta content="https://yehsheng.com/images/logo.png" property="og:image"/>'
        f'{nl}<meta content="{canon_val}" property="og:url"/>'
        f'{nl}<meta content="website" property="og:type"/>'
    )

    # Insert right after <meta content="..." name="description"/>
    insert_pos = m_desc.end()
    new_text = text[:insert_pos] + og_block + text[insert_pos:]
    return new_text, 5, None


def main():
    parser = argparse.ArgumentParser(description='Phase 1 Batch SEO Fix')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--dry-run', action='store_true', default=True, help='Preview changes without writing')
    group.add_argument('--apply', action='store_true', help='Apply changes to files')
    args = parser.parse_args()
    dry_run = not args.apply

    files = get_target_files()
    stats = {
        'task1': {'modified': [], 'skipped': []},
        'task2': {'modified': [], 'skipped': [], 'invalid_after': []},
        'task3': {'modified': [], 'skipped': []},
        'task4': {'modified': [], 'skipped': []},
    }
    total_files_changed = 0

    for f in files:
        with open(f, 'r', encoding='utf-8', newline='') as fp:
            orig_text = fp.read()

        text = orig_text

        # Task 1
        text, c1, r1 = task1_copyright_year(text, f)
        if c1 > 0:
            stats['task1']['modified'].append((f, c1))
        else:
            stats['task1']['skipped'].append((f, r1))

        # Task 2
        text, c2, r2 = task2_dedup_hreflang(text, f)
        if c2 > 0:
            stats['task2']['modified'].append((f, c2))
        else:
            stats['task2']['skipped'].append((f, r2))

        ok_hl, hl_err = verify_hreflang_tags(text, f)
        if not ok_hl:
            stats['task2']['invalid_after'].append((f, hl_err))

        # Task 3
        text, c3, r3 = task3_mobile_lang_links(text, f)
        if c3 > 0:
            stats['task3']['modified'].append((f, c3))
        else:
            stats['task3']['skipped'].append((f, r3))

        # Task 4
        if os.path.basename(f) == 'contact.html':
            text, c4, r4 = task4_contact_og_tags(text, f)
            if c4 > 0:
                stats['task4']['modified'].append((f, c4))
            else:
                stats['task4']['skipped'].append((f, r4))

        if text != orig_text:
            total_files_changed += 1
            if not dry_run:
                # Ensure writable if read-only attribute was set
                os.chmod(f, stat.S_IWRITE | stat.S_IREAD)
                with open(f, 'w', encoding='utf-8', newline='') as fp:
                    fp.write(text)

    mode_str = 'DRY-RUN (僅預覽不寫入)' if dry_run else 'APPLY (已寫入檔案)'
    print(f'=== 執行模式: {mode_str} | 掃描總頁數: {len(files)} | 變更檔案總數: {total_files_changed} ===\n')

    for t_key, t_name in [
        ('task1', '任務 1：版權年份 (2024 -> 2026)'),
        ('task2', '任務 2：移除重複的 hreflang (12 -> 6)'),
        ('task3', '任務 3：手機版 #mobileMenu 語系切換修正'),
        ('task4', '任務 4：contact.html 補齊 Open Graph (5 語系)'),
    ]:
        mod = stats[t_key]['modified']
        skp = stats[t_key]['skipped']
        total_repl = sum(c for _, c in mod)
        print(f'[{t_name}]')
        print(f'  修改頁數: {len(mod)} 頁 (共 {total_repl} 處替換)')
        print(f'  跳過頁數: {len(skp)} 頁')
        if skp:
            reasons = {}
            for pf, rs in skp:
                reasons.setdefault(rs, []).append(pf)
            for rs, flist in reasons.items():
                sample_str = ', '.join(flist[:6]) + (f' 等 {len(flist)} 頁' if len(flist) > 6 else '')
                print(f'    - 原因「{rs}」({len(flist)} 頁): {sample_str}')
        if t_key == 'task2':
            inv = stats['task2']['invalid_after']
            print(f'  驗證後不符 6 個標準 hreflang 的頁面數: {len(inv)} 頁')
            for pf, err in inv:
                print(f'    ⚠️ {pf}: {err}')
        print()


if __name__ == '__main__':
    main()

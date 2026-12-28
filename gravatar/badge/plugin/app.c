#include "dessen.h"

#define PAGE_W 552
#define PAGE_H 768
#define PAGE_BYTES (PAGE_W / 8 * PAGE_H)
#define MAX_PAGES 64

#define LIGHT_SECONDS 3
#define INVERT_SECONDS 10
#define HOME_SECONDS 10
#define OTHER_SECONDS 5
#define TOAST_SECONDS 3

static const char BOOK[] = "/badge.epub";
static const char TOAST[] = "Badge mode on";
static const char HELP[] = "Open badge.epub to start badge mode.";

static unsigned char page[PAGE_BYTES];
static char events[8192];
static char pages_path[256];
static int pages_len, page_count, bag[MAX_PAGES], bag_left;
static dsn_device_info info;

static int below(int n) { return (int)(dsn_random() % (unsigned)n); }

static int opened_by_badge(void) {
  char path[256];
  int len = dsn_config_path("app-events.jsonl", path, sizeof path);
  int n = len > 0 ? dsn_fs_read(path, len, events, sizeof events) : 0;
  if (len > 0) dsn_fs_delete(path, len);
  int start = n - 1;
  while (start > 0 && events[start - 1] != '\n') start--;
  static const char KEY[] = "\"book\":\"";
  for (int i = start < 0 ? 0 : start; i + 8 < n; i++) {
    int k = 0;
    while (k < 8 && events[i + k] == KEY[k]) k++;
    if (k < 8) continue;
    int end = i + 8, want = dsn__len(BOOK);
    while (end < n && events[end] != '"') end++;
    if (end == n || end - (i + 8) < want) return 0;
    for (k = 0; k < want; k++)
      if (events[end - want + k] != BOOK[k]) return 0;
    return 1;
  }
  return 0;
}

// A zero-size reply fails before any networking, but parks the app until the next UI tick.
static void rest(void) {
  static const char REQUEST[] = "GET http://localhost/\n";
  dsn_net_request(REQUEST, sizeof REQUEST - 1, page, 0, page, 0);
}

static int next_page(int current) {
  if (current != 0 || page_count < 2) return 0;
  if (!bag_left)
    for (; bag_left < page_count - 1; bag_left++) bag[bag_left] = bag_left + 1;
  int pick = below(bag_left), chosen = bag[pick];
  bag[pick] = bag[--bag_left];
  return chosen;
}

static int load(int index) {
  return dsn_fs_read_at(pages_path, pages_len, (unsigned)index * PAGE_BYTES, page, PAGE_BYTES) == PAGE_BYTES;
}

static void draw(int inverted, int toast) {
  int x = (info.panel_width - PAGE_W) / 2 - info.inset_left, y = (info.panel_height - PAGE_H) / 2 - info.inset_top;
  dsn_clear();
  if (inverted) dsn_fill(0, 0, info.width, info.height, DSN_BLACK);
  dsn_bitmap(x, y, PAGE_W, PAGE_H, page, PAGE_BYTES, PAGE_W, PAGE_H, DSN_BITMAP_BW, DSN_BITMAP_CENTER,
             inverted ? DSN_WHITE : DSN_BLACK, 0);
  if (toast) {
    int line = dsn_line_height(DSN_FONT_TITLE), w = info.width * 3 / 4, h = line * 2;
    int left = (info.width - w) / 2, top = (info.height - h) / 2;
    dsn_fill_round(left - 4, top - 4, w + 8, h + 8, DSN_WHITE, 16, DSN_CORNERS_ALL);
    dsn_fill_round(left, top, w, h, DSN_BLACK, 12, DSN_CORNERS_ALL);
    dsn_text_box(left, top + (h - line) / 2, w, line, TOAST, sizeof TOAST - 1, DSN_FONT_TITLE, DSN_ALIGN_CENTER, 1,
                 DSN_TEXT_BOLD | DSN_TEXT_INVERTED);
  }
  dsn_refresh();
}

static int show_help(const char *text) {
  int line = dsn_line_height(DSN_FONT_BODY);
  dsn_clear();
  dsn_text_box(line, info.height / 2 - line, info.width - 2 * line, 3 * line, text, dsn__len(text), DSN_FONT_BODY,
               DSN_ALIGN_CENTER, 3, 0);
  dsn_refresh();
  dsn_wait_event();
  return 0;
}

int main(void) {
  dsn_device(&info, sizeof info);
  if (!opened_by_badge()) return show_help(HELP);

  pages_len = dsn_config_path("pages.bin", pages_path, sizeof pages_path);
  while (page_count < MAX_PAGES &&
         dsn_fs_read_at(pages_path, pages_len, (unsigned)(page_count + 1) * PAGE_BYTES - 1, page, 1) == 1)
    page_count++;
  if (!page_count || !load(0)) return show_help("pages.bin is missing or damaged.");

  int current = 0, inverted = 0, toast = 1;
  draw(inverted, toast);
  unsigned started = dsn_time(), light_at = started, invert_at = started, page_at = started;

  for (;;) {
    rest();
    unsigned now = dsn_time();
    int dirty = 0;
    if (now - light_at >= LIGHT_SECONDS) {
      light_at = now;
      dsn_backlight(50 + below(51), below(101));
    }
    if (toast && now - started >= TOAST_SECONDS) toast = 0, dirty = 1;
    if (now - page_at >= (current ? OTHER_SECONDS : HOME_SECONDS)) {
      page_at = now;
      current = next_page(current);
      if (!load(current)) load(current = 0);
      dirty = 1;
    }
    if (now - invert_at >= INVERT_SECONDS) {
      invert_at = now;
      inverted = !inverted;
      dirty = 1;
    }
    if (dirty) draw(inverted, toast);
  }
}

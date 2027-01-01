/* One .exe with everything in it. tools/portable.py puts a zip with the program behind this one. The first start unpacks it
   into %LOCALAPPDATA%\ClaudioParty\app-ID, every start runs it from there. What people made and scored is next to it, so a
   newer .exe finds it. The last 48 bytes of the file: size of the zip (8), "CLPARTY1", and the ID (32, filled with zeros).

   package/ClaudioParty.exe is this program without a zip, built in this folder with:
   zig cc -target x86_64-windows-gnu -Os -s -municode -Wl,--subsystem,windows launcher.c miniz.c launcher.rc -lcomctl32 -lgdi32 -o ../../package/ClaudioParty.exe

   The ID begins with the program ("party-0.1-...", "cluno-0.4-..."), so that each one only tidies up after itself.

   package/games/GAME.exe is the same with the name and the icon of one game: see tools/make_icon.py.
   games/claudiosurf/package/ClaudioSurf.exe is the same with -DSURF and the icon of ClaudioSurf. */
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <commctrl.h>
#include <stdio.h>
#include <wchar.h>
#include "miniz.h"

#ifdef SURF
#define NAME L"ClaudioSurf"
#define FOLDER L"ClaudioSurf"
#define HOME L"BEATIT_HOME"                                                    /* the game wants to know its folder */
#define MARK "CLSURF01"
#define START L"beatit"
#define ROOM 300
#else
#ifdef GAME
#define NAME GAME
#else
#define NAME L"Claudio Party"
#endif
#define FOLDER L"ClaudioParty"
#define HOME L"CLAUDIO_HOME"
#define MARK "CLPARTY1"
#define START L"launcher"
#define ROOM 400                                                               /* MB on the disk */
#endif
#define TEXT2(x) L ## #x
#define TEXT1(x) TEXT2(x)
#define LONG_PATH 2048
static wchar_t self[LONG_PATH], home[LONG_PATH], app[LONG_PATH], part[LONG_PATH], problem[600];
static unsigned long long size, begin;
static char id[33], kind_of[33];                                               /* kind_of: "cluno-", or nothing if the ID begins with a number */
static volatile LONG done, total = 1, finished;

static void complain(const wchar_t *text) { MessageBoxW(NULL, text, NAME, MB_ICONERROR); }

static BOOL exists(const wchar_t *path) { return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES; }

static BOOL find_game(void) {
    unsigned char tail[48];
    FILE *file = _wfopen(self, L"rb");
    if (!file) return FALSE;
    BOOL good = !_fseeki64(file, -48, SEEK_END) && fread(tail, 1, 48, file) == 48 && !memcmp(tail + 8, MARK, 8);
    unsigned long long end = _ftelli64(file) - 48;
    fclose(file);
    if (!good) return FALSE;
    memcpy(&size, tail, 8);
    memcpy(id, tail + 16, 32);
    if ((id[0] < '0' || id[0] > '9') && strchr(id, '-')) memcpy(kind_of, id, strchr(id, '-') - id + 1);
    begin = end - size;
    return size < end;
}

static void remove_tree(const wchar_t *folder) {
    wchar_t path[LONG_PATH];
    WIN32_FIND_DATAW found;
    swprintf(path, LONG_PATH, L"%ls\\*", folder);
    HANDLE search = FindFirstFileW(path, &found);
    if (search != INVALID_HANDLE_VALUE) {
        do {
            if (!wcscmp(found.cFileName, L".") || !wcscmp(found.cFileName, L"..")) continue;
            swprintf(path, LONG_PATH, L"%ls\\%ls", folder, found.cFileName);
            if ((found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && !(found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) remove_tree(path);
            else if (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) RemoveDirectoryW(path);
            else DeleteFileW(path);
        } while (FindNextFileW(search, &found));
        FindClose(search);
    }
    RemoveDirectoryW(folder);
}

/* Older versions of the game, and what a start that was cut off left behind. One that is running cannot be renamed, and stays. */
static void tidy(void) {
    const wchar_t *kinds[] = { L"part-", L"app-" };
    for (int k = 0; k < 2; k++) {
        wchar_t path[LONG_PATH], away[LONG_PATH];
        WIN32_FIND_DATAW found;
        swprintf(path, LONG_PATH, L"%ls\\%ls%hs*", home, kinds[k], kind_of);
        HANDLE search = FindFirstFileW(path, &found);
        if (search == INVALID_HANDLE_VALUE) continue;
        do {
            swprintf(path, LONG_PATH, L"%ls\\%ls", home, found.cFileName);
            if (!(found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !_wcsicmp(path, app)) continue;
            swprintf(away, LONG_PATH, L"%ls\\part-%hsold-%lu-%lu", home, kind_of, GetCurrentProcessId(), GetTickCount());
            if (k == 0) remove_tree(path);
            else if (MoveFileW(path, away)) remove_tree(away);
        } while (FindNextFileW(search, &found));
        FindClose(search);
    }
}

static size_t put(void *file, mz_uint64 at, const void *data, size_t count) {
    (void)at;
    return fwrite(data, 1, count, (FILE *)file);
}

static BOOL unpack(void) {
    mz_zip_archive zip;
    mz_zip_archive_file_stat stat;
    memset(&zip, 0, sizeof zip);
    FILE *file = _wfopen(self, L"rb");
    if (!file || _fseeki64(file, begin, SEEK_SET) || !mz_zip_reader_init_cfile(&zip, file, size, 0)) {
        if (file) fclose(file);
        wcscpy(problem, L"This file is damaged. Please download it again.");
        return FALSE;
    }
    BOOL good = TRUE;
    CreateDirectoryW(part, NULL);
    total = mz_zip_reader_get_num_files(&zip);
    for (mz_uint n = 0; good && n < (mz_uint)total; n++) {
        wchar_t name[MZ_ZIP_MAX_ARCHIVE_FILENAME_SIZE], path[LONG_PATH];
        good = mz_zip_reader_file_stat(&zip, n, &stat) && MultiByteToWideChar(CP_UTF8, 0, stat.m_filename, -1, name, MZ_ZIP_MAX_ARCHIVE_FILENAME_SIZE);
        if (!good) break;
        swprintf(path, LONG_PATH, L"%ls\\%ls", part, name);
        for (wchar_t *c = path + wcslen(part) + 1; *c; c++)
            if (*c == L'/') { *c = 0; CreateDirectoryW(path, NULL); *c = L'\\'; }
        FILE *out = _wfopen(path, L"wb");
        good = out && mz_zip_reader_extract_to_callback(&zip, n, put, out, 0);
        if (out && fclose(out)) good = FALSE;
        InterlockedIncrement(&done);
    }
    mz_zip_reader_end(&zip);
    fclose(file);
    for (int attempt = 0; good && !MoveFileW(part, app); attempt++) {          /* a virus scanner may hold new files for a moment */
        if (attempt == 60) good = FALSE;
        Sleep(250);
    }
    if (!good) {
        ULARGE_INTEGER room = { 0 };
        GetDiskFreeSpaceExW(home, &room, NULL, NULL);
        swprintf(problem, 600, room.QuadPart < ROOM * 1000000ull ? L"There is not enough room on the disk. It needs " TEXT1(ROOM) L" MB in\n%ls" : L"It could not be unpacked into\n%ls\n\nTry it again, or download the file again.", home);
        remove_tree(part);
    }
    return good;
}

static DWORD WINAPI work(void *nothing) {
    (void)nothing;
    if (unpack()) tidy();
    InterlockedExchange(&finished, 1);
    return 0;
}

static LRESULT CALLBACK on_message(HWND window, UINT message, WPARAM w, LPARAM l) {
    if (message == WM_CLOSE) return 0;                                         /* it only takes seconds */
    if (message == WM_CTLCOLORSTATIC) { SetBkMode((HDC)w, TRANSPARENT); return (LRESULT)GetSysColorBrush(COLOR_WINDOW); }
    return DefWindowProcW(window, message, w, l);
}

static void unpack_with_window(HINSTANCE me) {
    INITCOMMONCONTROLSEX bars = { sizeof bars, ICC_PROGRESS_CLASS };
    InitCommonControlsEx(&bars);
    WNDCLASSW kind = { 0 };
    kind.lpfnWndProc = on_message;
    kind.hInstance = me;
    kind.hIcon = LoadIconW(me, MAKEINTRESOURCEW(1));
    kind.hCursor = LoadCursorW(NULL, IDC_ARROW);
    kind.hbrBackground = GetSysColorBrush(COLOR_WINDOW);
    kind.lpszClassName = NAME L" unpacking";
    RegisterClassW(&kind);
    RECT box = { 0, 0, 400, 104 };
    AdjustWindowRect(&box, WS_CAPTION | WS_SYSMENU, FALSE);
    int wide = box.right - box.left, high = box.bottom - box.top;
    HWND window = CreateWindowExW(WS_EX_APPWINDOW, kind.lpszClassName, NAME, WS_CAPTION | WS_SYSMENU | WS_VISIBLE, (GetSystemMetrics(SM_CXSCREEN) - wide) / 2,
                                  (GetSystemMetrics(SM_CYSCREEN) - high) / 2, wide, high, NULL, NULL, me, NULL);
    HWND text = CreateWindowExW(0, L"STATIC", L"Preparing " NAME L". Only the first time.", WS_CHILD | WS_VISIBLE | SS_CENTER, 20, 24, 360, 20, window, NULL, me, NULL);
    HWND bar = CreateWindowExW(0, PROGRESS_CLASSW, NULL, WS_CHILD | WS_VISIBLE, 40, 56, 320, 18, window, NULL, me, NULL);
    SendMessageW(text, WM_SETFONT, (WPARAM)GetStockObject(DEFAULT_GUI_FONT), TRUE);
    SendMessageW(bar, PBM_SETRANGE32, 0, 1000);
    HANDLE job = CreateThread(NULL, 0, work, NULL, 0, NULL);
    while (!finished) {
        MSG message;
        MsgWaitForMultipleObjects(1, &job, FALSE, 50, QS_ALLINPUT);
        while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&message); DispatchMessageW(&message); }
        SendMessageW(bar, PBM_SETPOS, (WPARAM)(1000.0 * done / total), 0);
    }
    CloseHandle(job);
    DestroyWindow(window);
}

int WINAPI wWinMain(HINSTANCE me, HINSTANCE before, PWSTR arguments, int show) {
    static wchar_t python[LONG_PATH], command[LONG_PATH + 100];
    (void)before; (void)arguments; (void)show;
    DWORD length = GetModuleFileNameW(NULL, self, LONG_PATH);
    if (!length || length >= LONG_PATH) return 1;
    if (!find_game()) {
        complain(L"This file is not complete. Please download it again.");
        return 1;
    }
    length = GetEnvironmentVariableW(HOME, home, LONG_PATH - 300);
    if (!length || length >= LONG_PATH - 300) {
        length = GetEnvironmentVariableW(L"LOCALAPPDATA", home, LONG_PATH - 300);
        if (!length || length >= LONG_PATH - 300) {
            complain(L"The folder %LOCALAPPDATA% was not found.");
            return 1;
        }
        wcscat(home, L"\\" FOLDER);
    }
    CreateDirectoryW(home, NULL);
    swprintf(app, LONG_PATH, L"%ls\\app-%hs", home, id);
    swprintf(part, LONG_PATH, L"%ls\\part-%hs%lu", home, kind_of, GetCurrentProcessId());
    swprintf(python, LONG_PATH, L"%ls\\python\\pythonw.exe", app);
    HANDLE turn = CreateMutexW(NULL, FALSE, NAME L" unpacking");         /* a second double-click waits for the first */
    WaitForSingleObject(turn, INFINITE);
    if (!exists(python)) {
        remove_tree(app);
        unpack_with_window(me);
    }
    ReleaseMutex(turn);
    if (problem[0]) {
        complain(problem);
        return 1;
    }
    SetEnvironmentVariableW(HOME, home);
    SetEnvironmentVariableW(L"CLAUDIO_EXE", self);                             /* games may lie next to it, see common/fetch.py */
    swprintf(command, LONG_PATH + 100, L"\"%ls\" -E -s -X utf8 -m " START, python);
    STARTUPINFOW start = { sizeof start };
    PROCESS_INFORMATION game;
    if (!CreateProcessW(NULL, command, NULL, NULL, FALSE, 0, NULL, app, &start, &game)) {
        complain(NAME L" could not start.");
        return 1;
    }
    AllowSetForegroundWindow(game.dwProcessId);
    CloseHandle(game.hThread);
    CloseHandle(game.hProcess);
    return 0;
}

#include "db.hpp"

#include <cstdio>

#include "file.hpp"
#include "pkgi.hpp"
#include "sha256.hpp"
#include "utils.hpp"

#include <fmt/format.h>

#include <boost/scope_exit.hpp>

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>

#include <stddef.h>

std::string pkgi_mode_to_string(Mode mode)
{
    switch (mode)
    {
#define RET(mode, str) \
    case Mode##mode:   \
        return str
        RET(Games,    "PSV 游戏");
        RET(Dlcs,     "PSV DLC");
        RET(Themes,   "PSV 主题");
        RET(Demos,    "PSV 试玩版");
        RET(PsmGames, "PSM 游戏");
        RET(PspGames, "PSP 游戏");
        RET(PspDlcs,  "PSP DLC");
        RET(PsxGames, "PS1 游戏");
#undef RET
    }
    return "unknown mode";
}

TitleDatabase::TitleDatabase(const std::string& dbPath) : _dbPath(dbPath)
{
}

bool pkgi_use_builtin_db = true;

static const char* pkgi_mode_to_file_name(Mode mode)
{
    switch (mode)
    {
    case ModeGames:
        return "titles_psvgames.tsv";
    case ModeDlcs:
        return "titles_psvdlcs.tsv";
    case ModeDemos:
        return "titles_psvdemos.tsv";
    case ModeThemes:
        return "titles_psvthemes.tsv";
    case ModePsmGames:
        return "titles_psmgames.tsv";
    case ModePspGames:
        return "titles_pspgames.tsv";
    case ModePspDlcs:
        return "titles_pspdlcs.tsv";
    case ModePsxGames:
        return "titles_psxgames.tsv";
    }
    throw formatEx<std::runtime_error>(
            "未知模式 {}", static_cast<int>(mode));
}

namespace
{
// 内置中文数据库随 VPK 打包在 app0:data 下，可用时返回其路径
std::string pkgi_builtin_db_source(Mode mode)
{
    if (!pkgi_use_builtin_db)
        return {};
    const auto name = pkgi_mode_to_file_name(mode);
    const auto candidates = {
            fmt::format("app0:data/{}", name),
            fmt::format("ux0:usagi-pkgj/zhcn_data/{}", name),
            fmt::format("ux0:usagi-pkgj/{}", name),
    };
    for (const auto& path : candidates)
    {
        if (pkgi_file_exists(path.c_str()))
            return path;
    }
    return {};
}

// 让目标位置的中文数据库与内置版本保持一致；返回 true 表示内置库可用
// 目标已存在且大小一致时不重复写入，避免每次启动都做 5MB 落盘
bool pkgi_sync_builtin_db(Mode mode, const std::string& dest)
{
    const auto src = pkgi_builtin_db_source(mode);
    if (src.empty())
        return false;

    const auto srcsize = pkgi_get_size(src.c_str());
    const auto dstsize = pkgi_get_size(dest.c_str());
    if (srcsize > 0 && srcsize == dstsize)
        return true;

    try
    {
        const auto data = pkgi_load(src);
        if (data.empty())
            return false;
        pkgi_save(dest, data.data(), static_cast<uint32_t>(data.size()));
        LOGF("内置中文数据库已就位: {} -> {} ({} 字节)", src, dest, data.size());
        return true;
    }
    catch (const std::exception& e)
    {
        LOGF("内置数据库复制失败 {}: {}", src, e.what());
        return false;
    }
}
}

// 判断某个模式是否自带随包中文表（全部 8 个模式在 VPK data 目录内）
static bool pkgi_mode_has_builtin_db(Mode mode)
{
    switch (mode)
    {
    case ModeGames:
    case ModeDlcs:
    case ModeDemos:
    case ModeThemes:
    case ModePsmGames:
    case ModePspGames:
    case ModePspDlcs:
    case ModePsxGames:
        return true;
    default:
        return false;
    }
}

// 启动时把 VPK 内置的中文表一次性铺到目标目录，
// 这样四个页签首次进入就有列表，不需要用户手动刷新
void pkgi_sync_all_builtin_dbs(const std::string& dbPath)
{
    if (!pkgi_use_builtin_db)
        return;

    static const Mode modes[] = {
            ModeGames,
            ModeDlcs,
            ModeDemos,
            ModeThemes,
            ModePsmGames,
            ModePspGames,
            ModePspDlcs,
            ModePsxGames};
    for (auto mode : modes)
    {
        const auto dest =
                fmt::format("{}/{}", dbPath, pkgi_mode_to_file_name(mode));
        if (pkgi_sync_builtin_db(mode, dest))
            LOGF("内置中文表就绪: {}", dest);
        else
            LOGF("内置中文表不可用（已阻止在线覆盖）: {}", dest);
    }
}

namespace
{
std::vector<const char*> pkgi_split_row(char** pptr, const char* end)
{
    auto& ptr = *pptr;

    std::vector<const char*> result;
    while (ptr != end && *ptr != '\n' && *ptr != '\r')
    {
        const char* field = ptr;
        while (ptr != end && *ptr != '\t' && *ptr != '\r' && *ptr != '\n')
            ++ptr;

        // 行尾可能是 CRLF、LF 或 CR，均视为该行结束；缺失 CR 时旧逻辑会把
        // 整个文件当成一行解析（表现为只有 1 条数据）。
        const char delim = (ptr == end) ? '\0' : *ptr;

        if (ptr != end)
            *ptr++ = 0;

        result.push_back(field);

        if (delim == '\0' || delim == '\r' || delim == '\n')
            break;
    }

    if (ptr != end && *ptr == '\n')
        ++ptr;

    return result;
}

enum class Column
{
    Region,
    Content,
    Name,
    NameOrg,
    AppVersion,
    Zrif,
    Url,
    Digest,
    Size,
    FwVersion,
    LastModification,
    SortKey,
};

int pkgi_get_column_number(Mode mode, Column column)
{
#define MAP_COL(name, i) \
    case Column::name:   \
        return i

    switch (mode)
    {
    case ModeGames:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Zrif, 4);
            MAP_COL(Content, 5);
            MAP_COL(LastModification, 6);
            MAP_COL(NameOrg, 7);
            MAP_COL(Size, 8);
            MAP_COL(Digest, 9);
            MAP_COL(FwVersion, 10);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 12);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModeDlcs:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Zrif, 4);
            MAP_COL(Content, 5);
            MAP_COL(LastModification, 6);
            MAP_COL(Size, 7);
            MAP_COL(Digest, 8);
            MAP_COL(NameOrg, -1);
            MAP_COL(FwVersion, -1);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 9);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModeDemos:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Zrif, 4);
            MAP_COL(Content, 5);
            MAP_COL(LastModification, 6);
            MAP_COL(NameOrg, 7);
            MAP_COL(Size, 8);
            MAP_COL(Digest, 9);
            MAP_COL(FwVersion, 10);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 12);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModeThemes:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Zrif, 4);
            MAP_COL(Content, 5);
            MAP_COL(LastModification, 6);
            MAP_COL(Size, 7);
            MAP_COL(Digest, 8);
            MAP_COL(NameOrg, -1);
            MAP_COL(FwVersion, -1);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 10);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModePsmGames:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Zrif, 4);
            MAP_COL(Content, 5);
            MAP_COL(LastModification, 6);
            MAP_COL(Size, 7);
            MAP_COL(Digest, 8);
            MAP_COL(NameOrg, -1);
            MAP_COL(FwVersion, -1);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 9);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModePsxGames:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Content, 4);
            MAP_COL(LastModification, 5);
            MAP_COL(NameOrg, 6);
            MAP_COL(Size, 7);
            MAP_COL(Digest, 8);
            MAP_COL(Zrif, -1);
            MAP_COL(FwVersion, -1);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 9);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModePspGames:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 3);
            MAP_COL(Url, 4);
            MAP_COL(Content, 5);
            MAP_COL(LastModification, 6);
            MAP_COL(Size, 9);
            MAP_COL(Digest, 10);
            MAP_COL(FwVersion, -1);
            MAP_COL(NameOrg, -1);
            MAP_COL(Zrif, -1);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 11);
        default:
            throw std::runtime_error("invalid column");
        }
    case ModePspDlcs:
        switch (column)
        {
            MAP_COL(Region, 1);
            MAP_COL(Name, 2);
            MAP_COL(Url, 3);
            MAP_COL(Content, 4);
            MAP_COL(LastModification, 5);
            MAP_COL(Size, 8);
            MAP_COL(Digest, 9);
            MAP_COL(FwVersion, -1);
            MAP_COL(NameOrg, -1);
            MAP_COL(Zrif, -1);
            MAP_COL(AppVersion, -1);
            MAP_COL(SortKey, 10);
        default:
            throw std::runtime_error("invalid column");
        }
    default:
        throw std::runtime_error("invalid mode");
    }
#undef MAP_COL
}

const char* get_or_empty(
        Mode mode, std::vector<const char*> const& v, Column column)
{
    const auto pos = pkgi_get_column_number(mode, column);
    if (pos < 0)
        return "";
    // 行尾制表符会让 pkgi_split_row 丢弃末尾空字段，导致本行字段数少于
    // 表头列数（例如 SHA256 为空的 DLC 行）。这里必须做边界检查，否则
    // v.at(pos) 会抛 out_of_range，令整个分类加载失败。
    if (static_cast<size_t>(pos) >= v.size())
        return "";
    return v[pos];
}
}

void TitleDatabase::update(Mode mode, Http* http, const std::string& update_url)
{
    const auto builtin_target =
            fmt::format("{}/{}", _dbPath, pkgi_mode_to_file_name(mode));
    if (pkgi_sync_builtin_db(mode, builtin_target))
    {
        // 已使用内置中文数据库，跳过在线下载
        db_total = 1;
        db_size = 1;
        return;
    }

    // 中文版开启内置库时，绝不允许在线英文表覆盖汉化表：即使内置表读取
    // 失败也直接返回，宁可提示刷新失败，也不要把中文改回英文
    if (pkgi_use_builtin_db && pkgi_mode_has_builtin_db(mode))
    {
        LOGF("内置中文表不可用，已阻止在线库覆盖: {}", builtin_target);
        db_total = 1;
        db_size = 1;
        return;
    }

    const auto tmppath = _dbPath + "/dbtmp.tsv";
    auto item_file = pkgi_create(tmppath);
    BOOST_SCOPE_EXIT_ALL(&)
    {
        if (item_file)
            pkgi_close(item_file);
    };

    std::vector<uint8_t> db_data(64 * 1024);
    db_total = 0;
    db_size = 0;

    LOGF("Fetching game database from: {}", update_url);

    http->start(update_url, 0);

    db_total = http->get_length();

    for (;;)
    {
        int read = http->read(db_data.data(), db_data.size());
        if (read == 0)
            break;
        db_size += read;

        pkgi_write(item_file, db_data.data(), read);
    }

    if (db_size == 0)
        throw std::runtime_error(
                "list is empty... check for newer pkgj version");
    if (db_size != db_total)
        throw std::runtime_error(
                "TSV file is truncated, check your Internet connection and "
                "retry");

    pkgi_close(item_file);
    item_file = nullptr;

    const auto filepath =
            fmt::format("{}/{}", _dbPath, pkgi_mode_to_file_name(mode));

    pkgi_rename(tmppath, filepath);

    LOG("Game database download complete");
}

namespace
{
const char* region_to_string(GameRegion region)
{
    switch (region)
    {
    case RegionASA:
        return "ASIA";
    case RegionEUR:
        return "EU";
    case RegionJPN:
        return "JP";
    case RegionUSA:
        return "US";
    default:
        throw std::runtime_error(fmt::format("unknown region {}", (int)region));
    }
}

std::set<std::string> filter_to_vector(uint32_t filter)
{
    std::set<std::string> ret;
#define HANDLE_REGION(reg)            \
    if (filter & DbFilterRegion##reg) \
    ret.insert(region_to_string(Region##reg))
    HANDLE_REGION(ASA);
    HANDLE_REGION(EUR);
    HANDLE_REGION(JPN);
    HANDLE_REGION(USA);
#undef HANDLE_REGION
    return ret;
}


// 安全解析文件大小：空值、含非数字字符或超长数字一律按未知(0)处理，
// 避免 std::stoll 抛异常导致整张表加载失败。
int64_t parse_size_or_zero(const char* s)
{
    if (!s || !*s)
        return 0;

    int64_t value = 0;
    for (const char* p = s; *p; ++p)
    {
        if (*p < '0' || *p > '9')
            return 0;
        if (value > (INT64_MAX - (*p - '0')) / 10)
            return 0;
        value = value * 10 + (*p - '0');
    }
    return value;
}

// 自然序比较：连续数字按数值大小比较（2 < 10，而不是 "10" < "2"），
// 其余字符不区分 ASCII 大小写逐字节比较；数字整体排在字母之前。
// 名称排序使用数据表末尾的拼音键，因此中文同样按 A→Z 排列。
int compare_natural(const char* a, const char* b)
{
    while (*a && *b)
    {
        const bool num_a = *a >= '0' && *a <= '9';
        const bool num_b = *b >= '0' && *b <= '9';

        if (num_a && num_b)
        {
            const char* pa = a;
            const char* pb = b;
            // 跳过前导零，但保留至少一位
            while (*pa == '0' && pa[1] >= '0' && pa[1] <= '9')
                ++pa;
            while (*pb == '0' && pb[1] >= '0' && pb[1] <= '9')
                ++pb;

            const char* ea = pa;
            while (*ea >= '0' && *ea <= '9')
                ++ea;
            const char* eb = pb;
            while (*eb >= '0' && *eb <= '9')
                ++eb;

            const auto len_a = static_cast<size_t>(ea - pa);
            const auto len_b = static_cast<size_t>(eb - pb);
            if (len_a != len_b)
                return len_a < len_b ? -1 : 1;

            const int cmp = std::memcmp(pa, pb, len_a);
            if (cmp)
                return cmp < 0 ? -1 : 1;

            a = ea;
            b = eb;
            continue;
        }

        if (num_a != num_b)
            return num_a ? -1 : 1;

        const int ca = std::tolower(static_cast<unsigned char>(*a));
        const int cb = std::tolower(static_cast<unsigned char>(*b));
        if (ca != cb)
            return ca < cb ? -1 : 1;

        ++a;
        ++b;
    }

    if (*a)
        return 1;
    if (*b)
        return -1;
    return 0;
}

bool lower(const DbItem& a, const DbItem& b, DbSort sort, DbSortOrder order)
{
    GameRegion reg_a = pkgi_get_region(a.titleid);
    GameRegion reg_b = pkgi_get_region(b.titleid);

    int64_t cmp = 0;
    if (sort == SortByTitle)
        cmp = a.titleid.compare(b.titleid);
    else if (sort == SortByRegion)
        cmp = static_cast<int64_t>(reg_a) - static_cast<int64_t>(reg_b);
    else if (sort == SortByName)
        cmp = compare_natural(
                (a.sort_key.empty() ? a.name : a.sort_key).c_str(),
                (b.sort_key.empty() ? b.name : b.sort_key).c_str());
    else if (sort == SortBySize)
    {
        // 大小未知(0)的条目不参与比较，统一排在后面
        const bool known_a = a.size > 0;
        const bool known_b = b.size > 0;
        if (known_a != known_b)
            cmp = known_a ? -1 : 1;
        else if (a.size != b.size)
            cmp = a.size < b.size ? -1 : 1;
    }
    else if (sort == SortByDate)
    {
        // 日期为空的条目（数据源缺失）统一排在后面
        const bool known_a = !a.date.empty();
        const bool known_b = !b.date.empty();
        if (known_a != known_b)
            cmp = known_a ? -1 : 1;
        else if (a.date != b.date)
            cmp = a.date < b.date ? -1 : 1;
    }
    else
        throw std::runtime_error(
                fmt::format("unknown sort order {}", (int)sort));

    if (cmp == 0)
        cmp = a.titleid.compare(b.titleid);

    if (order == SortDescending)
        cmp = -cmp;

    return cmp < 0;
}
}

void TitleDatabase::reload(
        Mode mode,
        uint32_t region_filter,
        DbSort sort_by,
        DbSortOrder sort_order,
        const std::string& search,
        const std::set<std::string>& installed_games)
{
    const auto filter_by_region =
            (region_filter & DbFilterAllRegions) != DbFilterAllRegions;
    const auto regions = filter_to_vector(region_filter);

    db.clear();
    _title_count = 0;

    const auto dbpath =
            fmt::format("{}/{}", _dbPath, pkgi_mode_to_file_name(mode));

    if (pkgi_use_builtin_db)
        pkgi_sync_builtin_db(mode, dbpath);
    if (!pkgi_file_exists(dbpath))
        return;

    auto db_data = pkgi_load(dbpath);

    auto ptr = reinterpret_cast<char*>(db_data.data());
    const auto end = reinterpret_cast<char*>(db_data.data() + db_data.size());

    // skip header
    while (ptr < end && *ptr != '\n')
        ptr++;
    if (ptr == end)
        return;
    ptr++; // \n

    unsigned line = 1;
    while (ptr < end && *ptr)
    {
        ++line;
        try
        {
            const auto fields = pkgi_split_row(&ptr, end);

            const std::string content =
                    get_or_empty(mode, fields, Column::Content);
            const std::string titleid =
                    content.size() >= 7 + 9 ? content.substr(7, 9) : "";
            const auto region = get_or_empty(mode, fields, Column::Region);
            const std::string name = get_or_empty(mode, fields, Column::Name);
            const auto name_org = get_or_empty(mode, fields, Column::NameOrg);
            const auto url = get_or_empty(mode, fields, Column::Url);
            const auto zrif = get_or_empty(mode, fields, Column::Zrif);
            const auto digest = get_or_empty(mode, fields, Column::Digest);
            const std::string size = get_or_empty(mode, fields, Column::Size);
            const std::string fw_version =
                    get_or_empty(mode, fields, Column::FwVersion);
            const auto last_modification =
                    get_or_empty(mode, fields, Column::LastModification);
            const std::string app_version =
                    get_or_empty(mode, fields, Column::AppVersion);
            const std::string sort_key =
                    get_or_empty(mode, fields, Column::SortKey);

            if (*url == '\0' || std::string(url) == "MISSING" ||
                std::string(url) == "CART ONLY" ||
                std::string(zrif) == "MISSING")
                continue;

            ++_title_count;

            if (filter_by_region && !regions.count(region))
                continue;

            if (!search.empty() &&
                !pkgi_stricontains(name.c_str(), search.c_str()) &&
                !pkgi_stricontains(titleid.c_str(), search.c_str()))
                continue;

            bool bdigest = true;
            std::array<uint8_t, 32> digest_array{};
            // SHA256 列可能为空（行尾制表符被丢弃），此时不能越过字符串
            // 末尾读取 64 字节
            if (std::strlen(digest) >= 64)
                digest_array = pkgi_hexbytes(digest, SHA256_DIGEST_SIZE);
            else
                bdigest = false;

            std::string full_name = name;
            if (!app_version.empty())
                full_name = fmt::format("{} ({})", name, app_version);
            if (!name.empty() && name.back() != ']' && fw_version > "3.60")
                full_name = fmt::format("{} [{}]", full_name, fw_version);

            if (!(region_filter & DbFilterInstalled) ||
                installed_games.find(titleid) != installed_games.end())
                db.push_back(DbItem{
                        PresenceUnknown,
                        titleid,
                        content,
                        0,
                        full_name,
                        name_org ? name_org : "",
                        zrif ? zrif : "",
                        url,
                        static_cast<bool>(bdigest),
                        digest_array,
                        parse_size_or_zero(size.c_str()),
                        last_modification,
                        app_version,
                        fw_version,
                        /*selected=*/false,
                        sort_key,
                        /*description=*/"",
                });
        }
        catch (const std::exception& e)
        {
            throw formatEx<std::runtime_error>(
                    "failed to parse line {}: {}", line, e.what());
        }
    }

    std::sort(
            db.begin(),
            db.end(),
            [&](const auto& a, const auto& b)
            { return lower(a, b, sort_by, sort_order); });

    LOGF("Database loaded: {}/{} items", db.size(), _title_count);

#ifndef PKGI_SIMULATOR
    if (FILE* df = fopen("ux0:/data/usagi_diag.log", "a"))
    {
        fprintf(
                df,
                "DB mode=%s count=%u total=%u filter=0x%X\n",
                pkgi_mode_to_file_name(mode),
                static_cast<unsigned>(db.size()),
                static_cast<unsigned>(_title_count),
                static_cast<unsigned>(region_filter));
        fclose(df);
    }
#endif
}

void TitleDatabase::get_update_status(uint32_t* updated, uint32_t* total)
{
    *updated = db_size;
    *total = db_total;
}

uint32_t TitleDatabase::count()
{
    return db.size();
}

uint32_t TitleDatabase::total()
{
    return _title_count;
}

DbItem* TitleDatabase::get(uint32_t index)
{
    return index < db.size() ? &db[index] : NULL;
}

DbItem* TitleDatabase::get_by_content(const char* content)
{
    for (size_t i = 0; i < db.size(); ++i)
        if (db[i].content == content)
            return &db[i];
    return NULL;
}

GameRegion pkgi_get_region(const std::string& titleid)
{
    if (titleid.size() < 4)
        return RegionUnknown;

    uint32_t first = get32le((uint8_t*)titleid.c_str());

#define ID(a, b, c, d)                                    \
    (uint32_t)(                                           \
            ((uint8_t)(d) << 24) | ((uint8_t)(c) << 16) | \
            ((uint8_t)(b) << 8) | ((uint8_t)(a)))

    // https://github.com/Yoti/pkg2zip/blob/master/pkg2zip.c#L241
    switch (first)
    {
    case ID('N', 'P', 'H', 'I'): // PS1
    case ID('N', 'P', 'H', 'J'): // PS1
    case ID('N', 'P', 'H', 'G'): // PSP
    case ID('N', 'P', 'H', 'H'): // PSP
    case ID('N', 'P', 'H', 'Z'): // PSP
    case ID('U', 'C', 'A', 'S'): // PSP
    case ID('U', 'L', 'A', 'S'): // PSP
    case ID('U', 'C', 'K', 'S'): // PSP KOR
    case ID('U', 'L', 'K', 'S'): // PSP KOR
    case ID('P', 'C', 'S', 'D'): // PSV
    case ID('P', 'C', 'S', 'H'): // PSV
    case ID('N', 'P', 'Q', 'A'): // PSM
        return RegionASA;

    case ID('N', 'P', 'E', 'E'): // PS1
    case ID('N', 'P', 'E', 'F'): // PS1
    case ID('N', 'P', 'E', 'G'): // PSP
    case ID('N', 'P', 'E', 'H'): // PSP
    case ID('N', 'P', 'E', 'X'): // PSP
    case ID('N', 'P', 'E', 'Z'): // PSP
    case ID('U', 'C', 'E', 'S'): // PSP
    case ID('U', 'L', 'E', 'S'): // PSP
    case ID('P', 'C', 'S', 'B'): // PSV
    case ID('P', 'C', 'S', 'F'): // PSV
    case ID('N', 'P', 'O', 'A'): // PSM
        return RegionEUR;

    case ID('N', 'P', 'J', 'I'): // PS1
    case ID('N', 'P', 'J', 'J'): // PS1 (1-790) and PSP-PCE (30000-30059)
    case ID('N', 'P', 'J', 'G'): // PSP
    case ID('N', 'P', 'J', 'H'): // PSP
    case ID('U', 'C', 'J', 'B'): // PSP
    case ID('U', 'C', 'J', 'M'): // PSP
    case ID('U', 'C', 'J', 'S'): // PSP
    case ID('U', 'L', 'J', 'M'): // PSP
    case ID('U', 'L', 'J', 'S'): // PSP
    case ID('P', 'C', 'S', 'C'): // PSV
    case ID('P', 'C', 'S', 'G'): // PSV
    case ID('N', 'P', 'P', 'A'): // PSM
        return RegionJPN;

    case ID('N', 'P', 'U', 'F'): // PS1 (1-686) and PSP-PCE (30000-30016)
    case ID('N', 'P', 'U', 'I'): // PS1
    case ID('N', 'P', 'U', 'J'): // PS1
    case ID('N', 'P', 'U', 'G'): // PSP
    case ID('N', 'P', 'U', 'H'): // PSP
    case ID('N', 'P', 'U', 'X'): // PSP
    case ID('N', 'P', 'U', 'Z'): // PSP
    case ID('U', 'C', 'U', 'S'): // PSP
    case ID('U', 'L', 'U', 'S'): // PSP
    case ID('P', 'C', 'S', 'A'): // PSV
    case ID('P', 'C', 'S', 'E'): // PSV
    case ID('N', 'P', 'N', 'A'): // PSM
        return RegionUSA;

    case ID('N', 'P', 'X', 'S'): // PSV
    case ID('P', 'C', 'S', 'I'): // PSV
        return RegionINT;

    default:
        return RegionUnknown;
    }
#undef ID
}

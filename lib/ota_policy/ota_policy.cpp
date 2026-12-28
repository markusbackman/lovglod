#include "ota_policy.h"

#include <cctype>
#include <cstdlib>
#include <cstring>

namespace OtaPolicy {

std::string manifestMessage(const char *version, const char *sha256Hex, uint32_t size) {
    std::string m = "lovglod-ota-manifest-v1\nversion=";
    m += version;
    m += "\nsha256=";
    m += sha256Hex;
    m += "\nsize=";
    m += std::to_string(size);
    m += "\n";
    return m;
}

namespace {

struct Parsed {
    unsigned long core[3] = {0, 0, 0};
    std::string   pre;                    // tomt = ingen pre-release
};

bool parseNumber(const char *&p, unsigned long &out) {
    if (!isdigit((unsigned char)*p)) return false;
    if (p[0] == '0' && isdigit((unsigned char)p[1])) return false;   // inga inledande nollor
    char *end = nullptr;
    out = strtoul(p, &end, 10);
    if (end - p > 9) return false;
    p = end;
    return true;
}

bool parse(const char *s, Parsed &out) {
    if (!s) return false;
    const char *p = s;
    for (int i = 0; i < 3; i++) {
        if (!parseNumber(p, out.core[i])) return false;
        if (i < 2) {
            if (*p != '.') return false;
            p++;
        }
    }
    if (*p == '-') {
        p++;
        const char *start = p;
        bool emptyPart = true;
        while (*p && *p != '+') {
            const char c = *p;
            if (c == '.') {
                if (emptyPart) return false;
                emptyPart = true;
            } else if (isalnum((unsigned char)c) || c == '-') {
                emptyPart = false;
            } else {
                return false;
            }
            p++;
        }
        if (emptyPart) return false;
        out.pre.assign(start, p - start);
    }
    if (*p == '+') {
        p++;
        if (!*p) return false;
        while (*p) {
            if (!isalnum((unsigned char)*p) && *p != '.' && *p != '-') return false;
            p++;
        }
    }
    return *p == '\0';
}

int cmpUl(unsigned long a, unsigned long b) { return a < b ? -1 : a > b ? 1 : 0; }

bool allDigits(const std::string &s) {
    for (char c : s) if (!isdigit((unsigned char)c)) return false;
    return !s.empty();
}

// Siffergrupper som tal, resten tecken för tecken: rc9 < rc10 < rc10b.
int naturalCompare(const std::string &a, const std::string &b) {
    size_t i = 0, j = 0;
    while (i < a.size() && j < b.size()) {
        if (isdigit((unsigned char)a[i]) && isdigit((unsigned char)b[j])) {
            size_t ie = i, je = j;
            while (ie < a.size() && isdigit((unsigned char)a[ie])) ie++;
            while (je < b.size() && isdigit((unsigned char)b[je])) je++;
            while (i < ie - 1 && a[i] == '0') i++;
            while (j < je - 1 && b[j] == '0') j++;
            if (ie - i != je - j) return ie - i < je - j ? -1 : 1;
            const int c = a.compare(i, ie - i, b, j, je - j);
            if (c) return c < 0 ? -1 : 1;
            i = ie;
            j = je;
        } else {
            if (a[i] != b[j]) return (unsigned char)a[i] < (unsigned char)b[j] ? -1 : 1;
            i++;
            j++;
        }
    }
    if (i < a.size()) return 1;
    if (j < b.size()) return -1;
    return 0;
}

int comparePre(const std::string &a, const std::string &b) {
    if (a.empty() || b.empty()) return a.empty() == b.empty() ? 0 : (a.empty() ? 1 : -1);
    size_t i = 0, j = 0;
    while (true) {
        const size_t ie = a.find('.', i), je = b.find('.', j);
        const std::string pa = a.substr(i, ie == std::string::npos ? std::string::npos : ie - i);
        const std::string pb = b.substr(j, je == std::string::npos ? std::string::npos : je - j);
        const bool na = allDigits(pa), nb = allDigits(pb);
        int c;
        if (na && nb)      c = naturalCompare(pa, pb);
        else if (na != nb) c = na ? -1 : 1;           // numeriska delar före alfanumeriska
        else               c = naturalCompare(pa, pb);
        if (c) return c;
        const bool ea = ie == std::string::npos, eb = je == std::string::npos;
        if (ea || eb) return ea == eb ? 0 : (ea ? -1 : 1);
        i = ie + 1;
        j = je + 1;
    }
}

}  // namespace

int compareVersions(const char *a, const char *b, bool *ok) {
    Parsed pa, pb;
    const bool good = parse(a, pa) && parse(b, pb);
    if (ok) *ok = good;
    if (!good) return 0;
    for (int i = 0; i < 3; i++) {
        const int c = cmpUl(pa.core[i], pb.core[i]);
        if (c) return c;
    }
    return comparePre(pa.pre, pb.pre);
}

bool isPrerelease(const char *version) {
    Parsed p;
    return parse(version, p) && !p.pre.empty();
}

Verdict judge(const char *current, const char *candidate, bool betaChannel) {
    bool ok = false;
    const int c = compareVersions(candidate, current, &ok);
    if (!ok)   return Verdict::Unparsable;
    if (c == 0) return Verdict::Same;
    if (c < 0)  return Verdict::Older;
    if (!betaChannel && isPrerelease(candidate)) return Verdict::PrereleaseOnStable;
    return Verdict::Install;
}

const char *describe(Verdict v) {
    switch (v) {
        case Verdict::Install:            return "nyare";
        case Verdict::Same:               return "samma version";
        case Verdict::Older:              return "äldre än den som körs — nedgradering vägras";
        case Verdict::PrereleaseOnStable: return "en pre-release, och lampan är i stabila kanalen";
        case Verdict::Unparsable:         return "versionen går inte att tolka";
    }
    return "?";
}

}  // namespace OtaPolicy

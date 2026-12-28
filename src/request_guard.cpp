#include "request_guard.h"

#include <cctype>

namespace RequestGuard {
namespace {

std::string lower(std::string s) {
    for (char &c : s) c = (char)std::tolower((unsigned char)c);
    return s;
}

// "Lovglod.local.:80" → "lovglod.local". Tom sträng om porten inte är 80:
// lampan lyssnar bara där, och allt annat är någon annans adress.
std::string normalizeAuthority(std::string a) {
    a = lower(a);
    const size_t colon = a.rfind(':');
    if (colon != std::string::npos && a.find(']') == std::string::npos) {
        if (a.substr(colon + 1) != "80") return std::string();
        a.erase(colon);
    }
    while (!a.empty() && a.back() == '.') a.pop_back();
    return a;
}

// "http://lovglod.local/x?y" → "lovglod.local". Tom sträng för allt som inte
// är http — lampan serverar bara http, och "null" är en sandlådad sida.
std::string authorityOf(const std::string &url) {
    static const std::string kScheme = "http://";
    if (lower(url.substr(0, kScheme.size())) != kScheme) return std::string();
    const std::string rest = url.substr(kScheme.size());
    const size_t end = rest.find_first_of("/?#");
    const std::string auth = end == std::string::npos ? rest : rest.substr(0, end);
    if (auth.find('@') != std::string::npos) return std::string();
    return normalizeAuthority(auth);
}

}  // namespace

bool hostAllowed(const std::string &host, const std::string &localIp,
                 const std::string &hostname) {
    const std::string h = normalizeAuthority(host);
    if (h.empty()) return false;
    if (!localIp.empty() && h == localIp) return true;
    const std::string name = lower(hostname);
    if (name.empty()) return false;
    if (h == name) return true;
    // Routrarnas egna domäner för DHCP-namn. Ingen av dem går att registrera
    // publikt (fritz.box ägs av AVM), så rebinding når inte hit. Inte .box
    // eller andra publika toppdomäner: lovglod.box kan vem som helst köpa.
    for (const char *suffix : {".local", ".lan", ".home", ".home.arpa", ".localdomain",
                               ".fritz.box"}) {
        if (h == name + suffix) return true;
    }
    return false;
}

bool sameOrigin(const std::string &host, const std::string &origin,
                const std::string &referer) {
    const std::string h = normalizeAuthority(host);
    if (!origin.empty()) return !h.empty() && authorityOf(origin) == h;
    if (!referer.empty()) return !h.empty() && authorityOf(referer) == h;
    return true;
}

}  // namespace RequestGuard

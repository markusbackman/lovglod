#pragma once
// Vilka releaser lampan får installera. Ren C++ utan Arduino, så att reglerna
// går att testa på datorn: pio test -e native.
//
// Signaturen över binären säger bara att CI byggt den — inte vilken version
// den är. Med setInsecure() kan den som sitter mellan lampan och GitHub skriva
// om release-JSON:en och erbjuda en gammal, äkta signerad binär under valfritt
// versionsnummer. Därför signerar CI också ett manifestmeddelande som binder
// ihop version, sha256 och storlek, och lampan installerar bara en version som
// är *nyare* än den som körs.

#include <cstdint>
#include <string>

namespace OtaPolicy {

// Det CI signerar (manifest_sig i firmware.json) och lampan verifierar.
// Måste vara byte för byte samma som i .github/workflows/release.yml.
std::string manifestMessage(const char *version, const char *sha256Hex, uint32_t size);

// Semver-ordning: 1.2.3 och 1.2.3-rc1 (+build ignoreras). Utgåvor med suffix
// kommer före utgåvan utan. Suffixdelar jämförs med siffror som tal, så att
// rc9 < rc10. ok sätts till false om någon av strängarna inte går att tolka.
int compareVersions(const char *a, const char *b, bool *ok = nullptr);

bool isPrerelease(const char *version);

enum class Verdict {
    Install,              // nyare och rätt kanal
    Same,                 // den som redan körs
    Older,                // nedgradering — vägras alltid
    PrereleaseOnStable,   // en rc till en lampa i stabila kanalen
    Unparsable,           // versionen går inte att jämföra
};

// Avgör versionen. Anropas först när manifestets signatur verifierats, så
// candidate är en version CI faktiskt publicerat.
Verdict judge(const char *current, const char *candidate, bool betaChannel);

const char *describe(Verdict v);

}  // namespace OtaPolicy

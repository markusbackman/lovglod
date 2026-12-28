// Reglerna för vilka releaser lampan får installera. Körs på datorn:
//   pio test -e native
#include <unity.h>

#include <ota_policy.h>

using OtaPolicy::Verdict;
using OtaPolicy::compareVersions;
using OtaPolicy::judge;

void setUp() {}
void tearDown() {}

static void ordning() {
    TEST_ASSERT_TRUE(compareVersions("1.9.1", "1.9.0") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.10.0", "1.9.9") > 0);
    TEST_ASSERT_TRUE(compareVersions("2.0.0", "1.99.99") > 0);
    TEST_ASSERT_EQUAL(0, compareVersions("1.9.0", "1.9.0"));
    TEST_ASSERT_EQUAL(0, compareVersions("1.9.0+abc", "1.9.0"));
}

static void prerelease_ordning() {
    TEST_ASSERT_TRUE(compareVersions("1.9.0", "1.9.0-rc6") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.9.0-rc10", "1.9.0-rc9") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.9.0-rc2", "1.9.0-rc1") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.3.0-beta.2", "1.3.0-beta.1") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.3.0-beta.10", "1.3.0-beta.9") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.3.0-rc1", "1.3.0-beta.9") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.0.0-dev", "0.9.0") > 0);
    TEST_ASSERT_TRUE(compareVersions("1.0.0", "1.0.0-dev") > 0);
}

static void otolkbara() {
    const char *bad[] = {"", "v1.2.3", "1.2", "1.2.3.4", "1.2.x", "01.2.3", "1.2.3-",
                         "1.2.3-rc..1", "1.2.3 ", "1.2.3-rc1+", "latest"};
    for (const char *b : bad) {
        bool ok = true;
        compareVersions(b, "1.0.0", &ok);
        TEST_ASSERT_FALSE_MESSAGE(ok, b);
        TEST_ASSERT_TRUE_MESSAGE(judge("1.9.1", b, true) == Verdict::Unparsable, b);
    }
    TEST_ASSERT_TRUE(judge(nullptr, "1.9.1", true) == Verdict::Unparsable);
}

// Fyndet: lampan installerade allt som inte var exakt samma version, äldre
// releaser inräknade. En äldre release vägras nu oavsett kanal.
static void nedgradering_vagras() {
    TEST_ASSERT_TRUE(judge("1.9.1", "1.8.0", false) == Verdict::Older);
    TEST_ASSERT_TRUE(judge("1.9.1", "1.8.0", true) == Verdict::Older);
    TEST_ASSERT_TRUE(judge("1.9.1", "1.0.0", false) == Verdict::Older);
    TEST_ASSERT_TRUE(judge("1.9.1", "1.9.1-rc3", true) == Verdict::Older);
    TEST_ASSERT_TRUE(judge("1.9.1-rc3", "1.9.1-rc2", true) == Verdict::Older);
    // Att gå ur betan rullar inte tillbaka till en äldre stabil.
    TEST_ASSERT_TRUE(judge("2.0.0-rc1", "1.9.1", false) == Verdict::Older);
}

static void uppgradering_godtas() {
    TEST_ASSERT_TRUE(judge("1.9.1", "1.9.2", false) == Verdict::Install);
    TEST_ASSERT_TRUE(judge("1.9.1", "2.0.0", false) == Verdict::Install);
    TEST_ASSERT_TRUE(judge("1.9.1-rc3", "1.9.1", false) == Verdict::Install);
    TEST_ASSERT_TRUE(judge("1.9.1", "1.9.2-rc1", true) == Verdict::Install);
    TEST_ASSERT_TRUE(judge("1.0.0-dev", "1.9.1", false) == Verdict::Install);
    TEST_ASSERT_TRUE(judge("1.9.1", "1.9.1", false) == Verdict::Same);
}

// /releases/latest ger aldrig en pre-release. Gör svaret det ändå är det
// inte GitHub som svarat, och en stabil lampa ska inte hamna i betan.
static void prerelease_till_stabil_vagras() {
    TEST_ASSERT_TRUE(judge("1.9.1", "1.9.2-rc1", false) == Verdict::PrereleaseOnStable);
    TEST_ASSERT_TRUE(judge("1.9.1", "2.0.0-rc1", false) == Verdict::PrereleaseOnStable);
}

// Signaturen täcker versionen: ett äkta manifest för 1.8.0 med versionen
// omskriven till 9.9.9 ger ett annat meddelande, och signaturen går inte ihop.
static void manifestmeddelandet() {
    const char *sha = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    TEST_ASSERT_EQUAL_STRING(
        "lovglod-ota-manifest-v1\n"
        "version=1.9.1\n"
        "sha256=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
        "size=1234567\n",
        OtaPolicy::manifestMessage("1.9.1", sha, 1234567).c_str());
    TEST_ASSERT_TRUE(OtaPolicy::manifestMessage("1.8.0", sha, 1) !=
                     OtaPolicy::manifestMessage("9.9.9", sha, 1));
    TEST_ASSERT_TRUE(OtaPolicy::manifestMessage("1.8.0", sha, 1) !=
                     OtaPolicy::manifestMessage("1.8.0", sha, 2));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(ordning);
    RUN_TEST(prerelease_ordning);
    RUN_TEST(otolkbara);
    RUN_TEST(nedgradering_vagras);
    RUN_TEST(uppgradering_godtas);
    RUN_TEST(prerelease_till_stabil_vagras);
    RUN_TEST(manifestmeddelandet);
    return UNITY_END();
}

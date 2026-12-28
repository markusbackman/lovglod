#pragma once
#include <string>

// Skydd mot att en främmande webbsida styr lampan genom besökarens webbläsare.
// Ren logik utan Arduino, så att den går att testa på datorn (pio test -e native).
namespace RequestGuard {

// Host-huvudet ska namnge lampan själv: dess IP, mDNS-namnet (lovglod.local)
// eller DHCP-namnet i routerns domän. En DNS-rebinding-attack bär angriparens
// domän här och stoppas.
bool hostAllowed(const std::string &host, const std::string &localIp,
                 const std::string &hostname);

// Origin (eller Referer, när Origin saknas) ska peka på samma värd som Host.
// Webbläsare skickar alltid Origin på POST mellan webbplatser; verktyg som
// testriggen och mockservern skickar varken eller och släpps igenom.
bool sameOrigin(const std::string &host, const std::string &origin,
                const std::string &referer);

}  // namespace RequestGuard

<?php
// Second factor for admins: codes from an authenticator app (TOTP, RFC 6238) and one-time recovery codes.
defined('IMAGES') || exit;

const BASE32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

/** Secrets are stored encrypted, the key comes from config.php. A copy of the data folder alone is not enough. */
function seal(string $plain): string
{
    $iv = random_bytes(12);
    $c = openssl_encrypt($plain, 'aes-256-gcm', hex2bin(mac('seal')), OPENSSL_RAW_DATA, $iv, $tag);
    return base64_encode($iv . $tag . $c);
}

function unseal(string $sealed): string
{
    $b = (string) base64_decode($sealed, true);
    $p = strlen($b) > 28 ? openssl_decrypt(substr($b, 28), 'aes-256-gcm', hex2bin(mac('seal')), OPENSSL_RAW_DATA, substr($b, 0, 12), substr($b, 12, 16)) : false;
    return $p === false ? '' : $p;
}

function base32(string $raw): string
{
    $bits = '';
    foreach (str_split($raw) as $c) {
        $bits .= sprintf('%08b', ord($c));
    }
    return implode('', array_map(fn($b) => BASE32[bindec(str_pad($b, 5, '0'))], str_split($bits, 5)));
}

function totp(string $secret, int $step): string
{
    $h = hash_hmac('sha1', pack('J', $step), $secret, true);
    $o = ord($h[19]) & 15;
    return sprintf('%06d', (unpack('N', substr($h, $o, 4))[1] & 0x7FFFFFFF) % 1000000);
}

/** Returns the time step of a right code, or 0. A step that was used before does not count again. */
function totp_step(string $secret, string $code, int $last = 0): int
{
    $code = preg_replace('/\s/', '', $code);
    $now = intdiv(time(), 30);
    foreach ([$now, $now - 1, $now + 1] as $s) {
        if ($secret !== '' && $s > $last && hash_equals(totp($secret, $s), $code)) {
            return $s;
        }
    }
    return 0;
}

function has_second(string $name): bool
{
    return !empty(admins()[$name]['totp']);
}

/** Address for the QR code of the app; it must fit into qr_svg(). */
function totp_url(string $name, string $secret): string
{
    do {
        $url = 'otpauth://totp/Campuswoche:' . rawurlencode($name) . '?secret=' . base32($secret) . '&issuer=Campuswoche';
        $name = mb_substr($name, 0, -1);
    } while (strlen($url) > 106 && $name !== '');
    return $url;
}

/** The secret offered during enrolment, kept until it has been confirmed with a code. */
function offered_secret(string $name): string
{
    $key = 'totp_' . substr(mac($name), 0, 30);
    $s = unseal(state($key));
    if ($s === '') {
        $s = random_bytes(20);
        state($key, seal($s));
    }
    return $s;
}

/** Confirm the new device. Returns the recovery codes, which are shown only this once, or null if the code was wrong. */
function enrol(string $name, string $code): ?array
{
    $secret = offered_secret($name);
    if (second_blocked($name) || !($step = totp_step($secret, $code))) {
        second_failed($name);
        return null;
    }
    $codes = [];
    change_admins(function (array $a) use ($name, $secret, $step, &$codes) {
        $a[$name]['totp'] = seal($secret);
        $a[$name]['last'] = $step;
        [$codes, $a[$name]['recovery']] = recovery_codes();
        return $a;
    });
    q('DELETE FROM state WHERE name=?', ['totp_' . substr(mac($name), 0, 30)]);
    audit('second_factor', $name);
    return $codes;
}

function recovery_codes(): array
{
    $codes = [];
    for ($i = 0; $i < 8; $i++) {
        $codes[] = substr($c = strtolower(base32(random_bytes(7))), 0, 5) . '-' . substr($c, 5, 5);
    }
    return [$codes, array_map(fn($c) => mac('recovery' . str_replace('-', '', $c)), $codes)];
}

function second_blocked(string $name): bool
{
    return val('SELECT COUNT(*) FROM attempts WHERE who=? AND created_at>?', [mac('second' . $name), now(-900)]) >= 10;
}

function second_failed(string $name): void
{
    q('INSERT INTO attempts (who, created_at) VALUES (?,?)', [mac('second' . $name), now()]);
}

/** Check a code from the app or a recovery code. Every code works once, also when it is sent twice at the same moment. */
function second_ok(string $name, string $code): bool
{
    if (second_blocked($name)) {
        return false;
    }
    $ok = false;
    change_admins(function (array $a) use ($name, $code, &$ok) {
        $me = $a[$name] ?? [];
        if ($step = totp_step(unseal($me['totp'] ?? ''), $code, $me['last'] ?? 0)) {
            $a[$name]['last'] = $step;
            $ok = true;
        } else {
            $i = array_search(mac('recovery' . preg_replace('/[^a-z2-7]/', '', strtolower($code))), $me['recovery'] ?? [], true);
            if ($i !== false) {
                array_splice($a[$name]['recovery'], $i, 1);
                $ok = true;
            }
        }
        return $a;
    });
    $ok || second_failed($name);
    return $ok;
}

/** After the right password: a signed cookie for five minutes that only allows to enter the code. */
function start_step(string $name): void
{
    $until = time() + 300;
    set_cookie('step', $until . '.' . bin2hex($name) . '.' . mac("step|$until|$name|" . admins()[$name]['hash']), $until);
}

function step_name(): ?string
{
    if (!preg_match('/^(\d{10})\.((?:[0-9a-f]{2})+)\.([0-9a-f]{64})$/', cookie('step'), $m) || $m[1] < time()) {
        return null;
    }
    $name = hex2bin($m[2]);
    $a = admins()[$name] ?? null;
    return $a && hash_equals(mac("step|$m[1]|$name|" . $a['hash']), $m[3]) ? $name : null;
}

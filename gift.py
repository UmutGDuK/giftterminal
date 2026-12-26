#!/usr/bin/env python3
"""Mutlu yıllar hediyesi: gift.exe animasyonunun Linux terminali sürümü.

Önce hediye kutusu açılır ve isim çıkar, ardından 0 ve 1'lerden oluşan
dönen yılbaşı ağacı gelir. Yalnız Python'un kendi kitaplığını kullanır.
"""
import argparse
import math
import os
import pwd
import random
import select
import signal
import sys
import termios
import textwrap
import time
import tty
import unicodedata

EN_AZ_EN, EN_AZ_BOY = 35, 18
KARE_SURESI = 1 / 25
ACILIS_SURESI = 6.2
KIZAK_ARALIGI, KIZAK_GECISI = 10, 2.7
AGAC_HIZI = 1.0        # saniyede radyan
YAN_YANA = 2.0         # terminal karakterinin boyu, eninin yaklaşık iki katı

KIZAK = (
    r"     _@_              /) /)  ",
    r"    (o o)   __       ( ..)   ",
    r"   /|_#_|__/  \______ /\ /\> ",
    r"   \_________/   ---  /  /  ",
    r"    `-------`               ",
)

# Yatay kayma, taban yüksekliği, en, boy, kutu rengi, kurdele rengi
ARKA_HEDIYELER = (
    (-0.39, 0.76, 0.075, 0.075, 95, 97),
    (0.38, 0.77, 0.085, 0.09, 96, 93),
    (-0.20, 0.73, 0.065, 0.065, 93, 91),
    (0.21, 0.73, 0.065, 0.07, 91, 97),
)
ON_HEDIYELER = (
    (-0.46, 0.89, 0.10, 0.11, 91, 93),
    (0.46, 0.88, 0.095, 0.10, 95, 97),
    (-0.28, 0.96, 0.12, 0.12, 96, 93),
    (0.30, 0.95, 0.105, 0.09, 93, 91),
    (0.07, 0.97, 0.075, 0.06, 91, 97),
)


class Cikis(Exception):
    """Kullanıcı kapattı veya terminal kapandı."""


class Tuval:
    """Bir karelik karakter ve renk ızgarası."""

    def __init__(self, en, boy):
        self.en, self.boy = en, boy
        self.harf = [[" "] * en for _ in range(boy)]
        self.renk = [[37] * en for _ in range(boy)]

    def koy(self, x, y, harf, renk):
        if 0 <= x < self.en and 0 <= y < self.boy:
            self.harf[y][x] = harf
            self.renk[y][x] = renk

    def yaz(self, x, y, metin, renk):
        for i, harf in enumerate(metin):
            self.koy(x + i, y, harf, renk)

    def satirlar(self):
        for harfler, renkler in zip(self.harf, self.renk):
            parca, son = [], None
            for harf, renk in zip(harfler, renkler):
                # Boşlukta yazı rengi görünmez; gereksiz renk kodu gönderme.
                if renk != son and harf != " ":
                    parca.append(f"\x1b[{renk}m")
                    son = renk
                parca.append(harf)
            yield "".join(parca)


class Terminal:
    """Ayrı ekranda çizer; çıkışta terminali bulduğu gibi bırakır."""

    def __enter__(self):
        self.cikti = sys.stdout.fileno()
        self.girdi = sys.stdin.fileno() if sys.stdin.isatty() else None
        self.eski_ayar = None
        self.onceki = []
        for sinyal in (signal.SIGTERM, signal.SIGHUP, signal.SIGTSTP):
            signal.signal(sinyal, self._kapat)
        if self.girdi is not None:
            self.eski_ayar = termios.tcgetattr(self.girdi)
            tty.setcbreak(self.girdi)
        # Ayrı ekran, imleç gizli, satır taşması kapalı, siyah zemin
        self._gonder("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[0;40m\x1b[2J")
        return self

    def __exit__(self, *_):
        try:
            self._gonder("\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")
        except OSError:
            pass
        if self.eski_ayar is not None:
            try:
                termios.tcsetattr(self.girdi, termios.TCSAFLUSH, self.eski_ayar)
            except termios.error:
                pass

    @staticmethod
    def _kapat(*_):
        raise Cikis

    def _gonder(self, metin):
        veri = metin.encode("utf-8", "replace")
        while veri:
            veri = veri[os.write(self.cikti, veri):]

    def boyut(self):
        return tuple(os.get_terminal_size(self.cikti))

    def ciz(self, tuval):
        yeni = list(tuval.satirlar())
        parca = []
        if len(yeni) != len(self.onceki) or tuval.en != self.onceki_en:
            parca.append("\x1b[0;40m\x1b[2J")
            self.onceki = [None] * len(yeni)
            self.onceki_en = tuval.en
        # Yalnız değişen satırlar gider; SSH üzerinden de akıcı kalır.
        for y, satir in enumerate(yeni):
            if satir != self.onceki[y]:
                parca.append(f"\x1b[{y + 1};1H{satir}")
        self.onceki = yeni
        if parca:
            # 2026: destekleyen terminal kareyi tek seferde gösterir, titreme olmaz.
            self._gonder("\x1b[?2026h" + "".join(parca) + "\x1b[?2026l")

    def bekle(self, sure):
        """Kare aralığını bekler; q veya Esc çıkıştır."""
        bitis = time.monotonic() + max(0, sure)
        while True:
            kalan = max(0, bitis - time.monotonic())
            if self.girdi is None:
                time.sleep(kalan)
                return
            if not select.select([self.girdi], [], [], kalan)[0]:
                return
            tus = os.read(self.girdi, 64)
            if tus in (b"q", b"Q", b"\x1b", b""):
                raise Cikis


class Acilis:
    """Sallanan kutu, açılan kapak, konfeti ve isim."""

    def __init__(self, isim):
        self.mesaj = f"Mutlu yıllar {isim}"
        r = random.Random(2412)
        self.konfeti = [
            ((r.random() - 0.5) * 1.35, -0.2 - r.random() * 0.65, r.random() * 0.2)
            for _ in range(240)
        ]

    def ciz(self, t, zaman):
        en, boy = t.en, t.boy
        aci = 0.0
        if zaman < 2.4:
            aci = 0.12 * math.sin(zaman * 15) * math.sin(math.pi * zaman / 2.4)
        kapak = min(1, max(0, (zaman - 2.4) / 0.8))
        patlama = zaman - 3.2

        ken = round(min(34, max(16, en * 0.38)))
        kboy = round(min(10, max(5, boy * 0.25)))
        sol, ust = round((en - ken) / 2), round(boy * 0.55)
        kutu = {}

        def bas(x, y, metin, renk):
            for i, harf in enumerate(metin):
                kutu[x + i, y] = (harf, renk)

        orta = sol + round(ken / 2)
        for y in range(kboy):
            bas(sol, ust + y, "|" + "#" * (ken - 2) + "|", 91)
            bas(sol + ken, ust + y - 1, "/::/", 31)
            bas(orta - 1, ust + y, "|||", 93)
        bas(sol, ust + kboy, "+" + "-" * (ken - 2) + "+", 93)
        bas(sol, ust, "+" + "-" * (ken - 2) + "+", 97)

        ky = ust - 1 - round(kapak * max(3, boy * 0.18))
        kx = sol + round(kapak * 3)
        bas(kx - 1, ky, "[" + "=" * ken + "]", 91)
        bas(kx, ky - 1, "_" * ken, 93)
        korta = kx + round(ken / 2)
        bas(korta - 4, ky - 2, r"\__><__/", 93)
        bas(korta - 1, ky, "|||", 93)
        self._dondur(t, kutu, aci, en / 2, ust + kboy)

        if patlama >= 0:
            self._patlat(t, patlama, ust)

    @staticmethod
    def _dondur(t, kutu, aci, mx, my):
        if aci == 0:
            for (x, y), (harf, renk) in kutu.items():
                t.koy(x, y, harf, renk)
            return
        # Her ekran noktasının kutudaki karşılığına bakılır; böylece eğik
        # kutunun içinde delik kalmaz.
        c, s = math.cos(aci), math.sin(aci)
        for y in range(t.boy):
            dy = (y - my) * YAN_YANA
            for x in range(t.en):
                dx = x - mx
                nokta = kutu.get((round(mx + dx * c + dy * s),
                                  round(my + (dy * c - dx * s) / YAN_YANA)))
                if nokta:
                    t.koy(x, y, *nokta)

    def _patlat(self, t, patlama, ust):
        en, boy = t.en, t.boy
        isim_y = round(ust - 1 - min(1, patlama / 0.8) * max(3, boy * 0.12))
        for i, (vx, vy, gecikme) in enumerate(self.konfeti):
            omur = patlama - gecikme
            if omur < 0:
                continue
            if omur > 1.3:      # ikinci patlama ismin çevresini dolu tutar
                omur -= 1.3
            t.koy(round(en * (0.5 + vx * omur)),
                  round(isim_y + boy * (vy * omur + 0.44 * omur * omur)),
                  "*+.o"[(i + round(omur * 9)) % 4], 91 + i % 7)
        for n, satir in enumerate(textwrap.wrap(self.mesaj, en - 4)):
            satir = f" {satir} "
            t.yaz(round((en - len(satir)) / 2), isim_y + n, satir, 97)


class Agac:
    """Dönen ağaç, kar, hediyeler ve kızak."""

    def __init__(self):
        self.noktalar = []
        for kat in range(3):
            for j in range(19):
                r = 0.025 + 0.012 * j + 0.055 * kat
                n = max(8, round(r * 230))
                for i in range(n):
                    a = 2 * math.pi * i / n
                    renk = random.choice((91, 93, 95, 96)) if random.randrange(9) == 0 else 92
                    self.noktalar.append((r * math.cos(a), 0.10 + kat * 0.17 + j * 0.016,
                                          r * math.sin(a), str(i & 1), renk))
        # x, y, saniyede düşme hızı
        self.kar = [[random.random(), random.random(), 0.07 + random.random() * 0.27]
                    for _ in range(260)]
        self.zemin = [random.randrange(3) == 0 for _ in range(1000)]

    def ciz(self, t, zaman, gecen):
        en, boy = t.en, t.boy
        orta = round(en / 2)
        olcek = min(en * 0.90, boy * YAN_YANA)

        for tane in self.kar:
            tane[1] += tane[2] * gecen
            if tane[1] >= 1:
                tane[0], tane[1] = random.random(), 0
            t.koy(round(tane[0] * (en - 1)), round(tane[1] * (boy - 1)), ".", 97)

        for h in ARKA_HEDIYELER:
            self._hediye(t, h, orta, olcek)
        self._yapraklar(t, zaman * AGAC_HIZI, orta, olcek)

        y = round(boy * 0.08)
        t.koy(orta, y, "*", 93)
        t.yaz(orta - 1, y + 1, "-+-", 93)
        for y in range(round(boy * 0.77), round(boy * 0.88) + 1):
            for x in range(orta - 2, orta + 3):
                t.koy(x, y, str((x + y) & 1), 32)

        for h in ON_HEDIYELER:
            self._hediye(t, h, orta, olcek)
        for x in range(en):
            if self.zemin[x % len(self.zemin)]:
                t.koy(x, boy - 1, "_", 97)
        self._kizak(t, zaman)

    def _yapraklar(self, t, aci, orta, olcek):
        ca, sa = math.cos(aci), math.sin(aci)
        derinlik = {}
        for nx, ny, nz, bit, renk in self.noktalar:
            z = nx * sa + nz * ca
            f = 1 / (1 - z * 0.65)
            x = round(orta + (nx * ca - nz * sa) * olcek * f)
            y = round((ny + 0.03) * t.boy + (f - 1) * t.boy * 0.18)
            if z <= derinlik.get((x, y), -100):
                continue
            derinlik[x, y] = z
            if renk != 92 and math.sin(aci * 5 + nx * 50) < -0.4:
                renk = 92           # ışık yanıp söner
            if renk == 92 and z < 0:
                renk = 32           # arka taraf koyu
            t.koy(x, y, bit, renk)

    @staticmethod
    def _hediye(t, hediye, orta, olcek):
        kayma, taban, en, boy, kutu, kurdele = hediye
        en, boy = max(3, round(olcek * en)), max(2, round(t.boy * boy))
        taban = round(t.boy * taban)
        sol, ust = round(orta + kayma * olcek - en / 2), taban - boy
        kx = sol + round(en / 2)
        for y in range(ust, taban + 1):
            for x in range(sol, sol + en + 1):
                if x == kx or y == ust + 1:
                    t.koy(x, y, "+", kurdele)
                else:
                    t.koy(x, y, "#", kutu)
        t.yaz(kx - 1, ust - 1, "<o>", kurdele)

    @staticmethod
    def _kizak(t, zaman):
        an = zaman % KIZAK_ARALIGI
        if an >= KIZAK_GECISI:
            return
        sol = round(-30 + (t.en + 30) * an / KIZAK_GECISI)
        for y, satir in enumerate(KIZAK):
            for x, harf in enumerate(satir):
                if harf != " ":
                    t.koy(sol + x, y, harf, 97 if y == 1 else 91 if x < 15 else 93)


def hesap_adi():
    """Linux hesabındaki tam ad, yoksa kullanıcı adı, o da yoksa Dostum."""
    try:
        # sudo ile açılınca root'un değil, komutu yazan kişinin adı çıksın.
        hesap = pwd.getpwuid(int(os.environ.get("SUDO_UID") or os.getuid()))
    except (KeyError, ValueError):
        return "Dostum"
    ad = hesap.pw_gecos.split(",")[0].strip() or hesap.pw_name
    return ad[:1].upper() + ad[1:] or "Dostum"


def temizle(isim):
    isim = unicodedata.normalize("NFC", isim)
    return " ".join("".join(h if h.isprintable() else " " for h in isim).split())


def oynat(terminal, isim):
    acilis, agac = Acilis(isim), Agac()
    zaman, son = 0.0, time.monotonic()
    while True:
        basla = time.monotonic()
        gecen, son = min(0.2, basla - son), basla
        en, boy = terminal.boyut()
        tuval = Tuval(en, boy)
        if en < EN_AZ_EN or boy < EN_AZ_BOY:
            # Pencere büyüyünce kaldığı yerden sürer.
            for y, satir in enumerate(("Pencereyi büyüt", f"En az {EN_AZ_EN}x{EN_AZ_BOY}")):
                tuval.yaz(0, y, satir, 93)
        else:
            zaman += gecen
            if zaman < ACILIS_SURESI:
                acilis.ciz(tuval, zaman)
            else:
                agac.ciz(tuval, zaman - ACILIS_SURESI, gecen)
        terminal.ciz(tuval)
        terminal.bekle(KARE_SURESI - (time.monotonic() - basla))


def main():
    secenek = argparse.ArgumentParser(
        description="Terminalde yılbaşı hediyesi. Çıkmak için q, Esc veya Ctrl+C.")
    secenek.add_argument("isim", nargs="*", help="kutudan çıkacak isim (boşsa hesap adı)")
    isim = temizle(" ".join(secenek.parse_args().isim)) or temizle(hesap_adi())
    if not sys.stdout.isatty():
        sys.exit("Bu animasyon bir terminal penceresinde çalıştırılmalı.")
    try:
        with Terminal() as terminal:
            oynat(terminal, isim)
    except (Cikis, KeyboardInterrupt, OSError):
        pass


if __name__ == "__main__":
    main()

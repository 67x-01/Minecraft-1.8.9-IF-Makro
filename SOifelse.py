import ctypes
import os
import random
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable
from tkinter import PhotoImage

import customtkinter as ctk
from pynput import keyboard, mouse


ZEMIN = "#07061a"
YAN = "#120c35"
PANEL = "#0e0a28"
MOR = "#4c2bd9"
NEON = "#8b5cf6"
METIN = "#f8fafc"
YAZILIM = "#22d3ee"
SIFIR = "#64748b"
HATA = "#fb7185"

OYUN_ANAHTAR = "minecraft"


def kaynak_yolu(dosya: str) -> str:
    kok = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(kok, dosya)


user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32

try:
    user32.SetProcessDPIAware()
except Exception:
    pass


INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", INPUT_UNION)]


def fare_gonder(bayrak: int) -> bool:
    girdi = INPUT(
        type=INPUT_MOUSE,
        u=INPUT_UNION(
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=0,
                dwFlags=bayrak,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    sonuc = user32.SendInput(1, ctypes.byref(girdi), ctypes.sizeof(INPUT))
    return sonuc == 1


def sol_tik() -> bool:
    return fare_gonder(MOUSEEVENTF_LEFTDOWN) and fare_gonder(MOUSEEVENTF_LEFTUP)


def aktif_pencere_basligi() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    uzunluk = user32.GetWindowTextLengthW(hwnd)
    if uzunluk <= 0:
        return ""
    tampon = ctypes.create_unicode_buffer(uzunluk + 1)
    user32.GetWindowTextW(hwnd, tampon, uzunluk + 1)
    return tampon.value


def oyun_onde(filtre: bool) -> bool:
    if not filtre:
        return True
    baslik = aktif_pencere_basligi().lower()
    return OYUN_ANAHTAR in baslik and "launcher" not in baslik


def tus_metni(tus) -> str:
    if isinstance(tus, keyboard.Key):
        return tus.name.lower()
    return str(tus).replace("'", "").lower()


def fare_tus_metni(tus) -> str:
    isim = str(tus).lower()
    if "." in isim:
        isim = isim.split(".")[-1]
    return f"mouse:{isim}"


@dataclass
class MakroDurumu:
    aktif: bool = False
    sag_basili: bool = False
    isim: str = ""


class MakroMotoru:
    def __init__(
        self,
        pencere_filtresi: Callable[[], bool],
        kilic_slotu: Callable[[], int],
        olta_slotu: Callable[[], int],
        cps_ayar: Callable[[], int],
        blok_cps_ayar: Callable[[], int],
        olta_ms_ayar: Callable[[], int],
        fare_sinyali: Callable[[str, bool], None],
        bitis_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.pencere_filtresi = pencere_filtresi
        self.kilic_slotu = kilic_slotu
        self.olta_slotu = olta_slotu
        self.cps_ayar = cps_ayar
        self.blok_cps_ayar = blok_cps_ayar
        self.olta_ms_ayar = olta_ms_ayar
        self.fare_sinyali = fare_sinyali
        self.bitis_callback = bitis_callback
        self.durum = MakroDurumu()
        self._kilit = threading.Lock()
        self._thread: threading.Thread | None = None
        self._dur = threading.Event()
        self._klavye = keyboard.Controller()
        self._son_hata = ""

    def ayarla(self, aktif: bool) -> None:
        with self._kilit:
            if aktif == self.durum.aktif:
                return
            self.durum.aktif = aktif
            if aktif:
                self._dur.clear()
                self._thread = threading.Thread(
                    target=self._dongu, daemon=True, name="minecraft-makro"
                )
                self._thread.start()
            else:
                self._dur.set()
        if not aktif:
            thread = self._thread
            if thread and thread is not threading.current_thread():
                thread.join(timeout=0.2)
            self._sag_birak()

    def _sag_birak(self) -> None:
        with self._kilit:
            if self.durum.sag_basili:
                self.fare_sinyali("right", False)
                fare_gonder(MOUSEEVENTF_RIGHTUP)
                self.durum.sag_basili = False

    def _dongu(self) -> None:
        while not self._dur.is_set():
            with self._kilit:
                etkin = self.durum.aktif
            if not etkin:
                break

            if not self.pencere_filtresi():
                self._sag_birak()
                continue

            if self.durum.isim == "olta":
                if not self._olta_tikla():
                    self.ayarla(False)
                    if self.bitis_callback:
                        self.bitis_callback("olta")
                    break
                continue

            if self.durum.isim == "muzik":
                if not etkin:
                    break
                try:
                    self.fare_sinyali("left", True)
                    sol_tik()
                    self.fare_sinyali("left", False)
                except Exception as hata:
                    self._son_hata = str(hata)
                    self.ayarla(False)
                    break
                bekleme = max(0.01, self._bekleme_suresi(self.cps_ayar()))
                if self._dur.wait(bekleme):
                    break
                continue

            if self.durum.isim == "blok":
                if not etkin:
                    break
                try:
                    self.fare_sinyali("right", True)
                    fare_gonder(MOUSEEVENTF_RIGHTDOWN)
                    if self._dur.wait(min(0.04, 0.5 / max(1, self.blok_cps_ayar()))):
                        self.fare_sinyali("right", False)
                        fare_gonder(MOUSEEVENTF_RIGHTUP)
                        break
                    self.fare_sinyali("right", False)
                    fare_gonder(MOUSEEVENTF_RIGHTUP)
                except Exception as hata:
                    self._son_hata = str(hata)
                    fare_gonder(MOUSEEVENTF_RIGHTUP)
                    self.ayarla(False)
                    break
                bekleme = max(0.01, self._bekleme_suresi(self.blok_cps_ayar()))
                if self._dur.wait(bekleme):
                    break

    @staticmethod
    def _bekleme_suresi(cps: int) -> float:
        cps = max(1, min(100, cps))
        taban = 1.0 / cps
        return taban * random.uniform(0.92, 1.08)

    def _olta_tikla(self) -> bool:
        with self._kilit:
            if not self.durum.aktif or self.durum.isim != "olta":
                return False
            if self.durum.sag_basili:
                fare_gonder(MOUSEEVENTF_RIGHTUP)
                self.durum.sag_basili = False

        kilic_slot = self.kilic_slotu()
        olta_slot = self.olta_slotu()
        if kilic_slot == olta_slot or not (1 <= kilic_slot <= 9) or not (1 <= olta_slot <= 9):
            return False

        bekleme = max(20, min(2000, self.olta_ms_ayar())) / 1000.0
        bekleme = max(0.05, bekleme * random.uniform(0.96, 1.04))
        try:
            self._klavye.press(str(olta_slot))
            self._klavye.release(str(olta_slot))
        except Exception:
            return False
        if self._dur.wait(bekleme):
            try:
                self._klavye.press(str(kilic_slot))
                self._klavye.release(str(kilic_slot))
            except Exception:
                pass
            return False

        self.fare_sinyali("right", True)
        if not fare_gonder(MOUSEEVENTF_RIGHTDOWN):
            self._klavye.press(str(kilic_slot))
            self._klavye.release(str(kilic_slot))
            self.ayarla(False)
            return False
        with self._kilit:
            self.durum.sag_basili = True

        if self._dur.wait(0.05):
            self._sag_birak()
            self._klavye.press(str(kilic_slot))
            self._klavye.release(str(kilic_slot))
            self.ayarla(False)
            return False

        self._sag_birak()
        if self._dur.wait(max(0.05, bekleme)):
            self._klavye.press(str(kilic_slot))
            self._klavye.release(str(kilic_slot))
            return False
        self._klavye.press(str(kilic_slot))
        self._klavye.release(str(kilic_slot))
        return False

    def kapat(self) -> None:
        self.ayarla(False)
        self._sag_birak()


class Uygulama:
    def __init__(self) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.pencere = ctk.CTk(fg_color=ZEMIN)
        self.pencere.title("Minecraft Makro Merkezi")
        try:
            self.pencere.iconbitmap(kaynak_yolu("app.ico"))
        except Exception:
            pass
        self.pencere.geometry("760x620")
        self.pencere.minsize(700, 560)
        self.pencere.protocol("WM_DELETE_WINDOW", self.kapat)

        self.tuslar = {"muzik": "f8", "olta": "f9", "blok": "f10"}
        self.acik = {"muzik": False, "olta": False, "blok": False}
        self.bekleyen: str | None = None
        self.durumlar: dict[str, ctk.CTkLabel] = {}
        self.butonlar: dict[str, ctk.CTkButton] = {}
        self.kilic_slotu = ctk.StringVar(value="1")
        self.olta_slotu = ctk.StringVar(value="3")
        self.muzik_cps = ctk.StringVar(value="10")
        self.blok_cps = ctk.StringVar(value="10")
        self.olta_ms = ctk.StringVar(value="300")
        self._hata_metni = ctk.StringVar(value="")
        self._fare_sinyalleri: deque[tuple[str, bool]] = deque()
        self.durum_motoru = MakroMotoru(
            lambda: oyun_onde(True),
            lambda: self._slot_degeri(self.kilic_slotu.get()),
            lambda: self._slot_degeri(self.olta_slotu.get()),
            lambda: self._cps_degeri(self.muzik_cps.get()),
            lambda: self._cps_degeri(self.blok_cps.get()),
            lambda: self._ms_degeri(self.olta_ms.get()),
            self._sentetik_fare_isaretle,
            lambda ad: self.pencere.after(0, lambda: self._makro_bitti(ad)),
        )

        self.kilic_resim = PhotoImage(
            file=kaynak_yolu(os.path.join("assets", "diamond_sword.png"))
        ).subsample(4)
        self.olta_resim = PhotoImage(
            file=kaynak_yolu(os.path.join("assets", "fishing_rod.png"))
        ).subsample(4)
        self.blok_resim = PhotoImage(
            file=kaynak_yolu(os.path.join("assets", "white_wool.png"))
        ).subsample(8)
        self._tasarimi_yap()
        self._dinleyici = keyboard.Listener(
            on_press=self._klavye_basma,
            on_release=self._klavye_birakma,
        )
        self._dinleyici.start()
        self._fare_dinleyici = mouse.Listener(
            on_click=self._fare_basma,
        )
        self._fare_dinleyici.start()

    @staticmethod
    def _slot_degeri(deger: str) -> int:
        try:
            return int(deger)
        except ValueError:
            return 0

    @staticmethod
    def _cps_degeri(deger: str) -> int:
        try:
            return max(1, min(100, int(deger)))
        except ValueError:
            return 10

    @staticmethod
    def _ms_degeri(deger: str) -> int:
        try:
            return max(20, min(2000, int(deger)))
        except ValueError:
            return 300

    def _sentetik_fare_isaretle(self, buton: str, basildi: bool) -> None:
        self._fare_sinyalleri.append((buton, basildi))

    def _tasarimi_yap(self) -> None:
        yan = ctk.CTkFrame(self.pencere, width=190, fg_color=YAN, corner_radius=0)
        yan.pack(side="left", fill="y")
        yan.pack_propagate(False)

        ctk.CTkLabel(
            yan,
            text="Minecraft",
            text_color=METIN,
            font=("Segoe UI", 24, "bold"),
        ).pack(pady=(28, 2))
        ctk.CTkLabel(
            yan,
            text="Makro Merkezi",
            text_color=YAZILIM,
            font=("Segoe UI", 12),
        ).pack(pady=(0, 30))

        ctk.CTkButton(
            yan,
            text="Makrolar",
            height=42,
            fg_color=MOR,
            hover_color=NEON,
            corner_radius=22,
            command=lambda: self.sayfa_goster("makro"),
        ).pack(fill="x", padx=16, pady=5)
        ctk.CTkButton(
            yan,
            text="Ayarlar",
            height=42,
            fg_color="transparent",
            hover_color=NEON,
            corner_radius=22,
            command=lambda: self.sayfa_goster("ayar"),
        ).pack(fill="x", padx=16, pady=5)

        govde = ctk.CTkFrame(
            self.pencere,
            fg_color=PANEL,
            border_color=NEON,
            border_width=2,
            corner_radius=18,
        )
        govde.pack(side="left", fill="both", expand=True, padx=14, pady=14)

        self.sayfalar = {}
        self.sayfalar["makro"] = ctk.CTkFrame(govde, fg_color="transparent")
        self.sayfalar["ayar"] = ctk.CTkFrame(govde, fg_color="transparent")

        makro = self.sayfalar["makro"]
        ctk.CTkLabel(
            makro,
            text="Makrolar",
            text_color=METIN,
            font=("Segoe UI", 22, "bold"),
        ).pack(anchor="w", padx=18, pady=(18, 4))
        ctk.CTkLabel(
            makro,
            text="Bir makroyu seçip kısayol tuşunu değiştirebilirsiniz.",
            text_color=SIFIR,
        ).pack(anchor="w", padx=18, pady=(0, 16))

        self._makro_satiri(makro, "muzik", "Oto Tık", "Sol tık makrosu")
        self._makro_satiri(
            makro,
            "olta",
            "Olta",
            "1.8.9 PvP için kısa at/çek döngüsü",
        )
        self._makro_satiri(makro, "blok", "Blok", "Blok koyma makrosu")
        self._sayfa_goster("makro")

        ayar = self.sayfalar["ayar"]
        ctk.CTkLabel(
            ayar,
            text="Ayarlar",
            text_color=METIN,
            font=("Segoe UI", 22, "bold"),
        ).pack(anchor="w", padx=18, pady=(18, 16))
        ctk.CTkLabel(
            ayar,
            text="Sabit güvenlik filtresi",
            text_color=METIN,
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=18, pady=(8, 4))
        ctk.CTkLabel(
            ayar,
            text="Makrolar yalnızca Minecraft ön plandayken çalışır.",
            text_color=SIFIR,
            wraplength=420,
        ).pack(anchor="w", padx=18)

        ctk.CTkLabel(
            ayar,
            text="Olta makrosu: Sağ tıkı kısa basıp bırakır, ardından yeniden atar.",
            text_color=SIFIR,
            wraplength=420,
        ).pack(anchor="w", padx=18, pady=(18, 0))
        ctk.CTkLabel(
            ayar,
            textvariable=self._hata_metni,
            text_color=HATA,
            wraplength=420,
        ).pack(anchor="w", padx=18, pady=(10, 0))

    def _makro_satiri(self, ebeveyn, ad: str, baslik: str, aciklama: str) -> None:
        kart = ctk.CTkFrame(ebeveyn, fg_color="#17143b", corner_radius=14)
        kart.pack(fill="x", padx=18, pady=8)

        ikon = ctk.CTkCanvas(
            kart, width=42, height=42, bg="#17143b", highlightthickness=0
        )
        ikon.grid(row=0, column=0, rowspan=2, padx=(14, 8), pady=10)
        if ad == "muzik":
            resim = self.kilic_resim
        elif ad == "olta":
            resim = self.olta_resim
        else:
            resim = self.blok_resim
        ikon.create_image(21, 21, image=resim)

        ctk.CTkLabel(
            kart,
            text=baslik,
            text_color=METIN,
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=1, sticky="w", padx=8, pady=(12, 2))
        ctk.CTkLabel(
            kart,
            text=aciklama,
            text_color=SIFIR,
            font=("Segoe UI", 11),
        ).grid(row=1, column=1, sticky="w", padx=8, pady=(0, 12))

        self.durumlar[ad] = ctk.CTkLabel(
            kart,
            text="Kapalı",
            text_color=SIFIR,
            font=("Segoe UI", 13, "bold"),
        )
        self.durumlar[ad].grid(row=0, column=2, rowspan=2, padx=10)

        self.butonlar[ad] = ctk.CTkButton(
            kart,
            text=f"Tuş: {self.tuslar[ad].upper()}",
            width=120,
            fg_color=MOR,
            hover_color=NEON,
            command=lambda: self.tus_ata(ad),
        )
        self.butonlar[ad].grid(row=0, column=3, rowspan=2, padx=8, pady=12)

        ctk.CTkButton(
            kart,
            text="Başlat",
            width=82,
            fg_color=NEON,
            hover_color="#a78bfa",
            command=lambda: self.degistir(ad),
        ).grid(row=0, column=4, rowspan=2, padx=(0, 16), pady=12)

        if ad == "muzik":
            ctk.CTkLabel(kart, text="CPS (1-100)").grid(
                row=2, column=1, sticky="w", padx=8, pady=(0, 10)
            )
            ctk.CTkEntry(
                kart,
                width=56,
                textvariable=self.muzik_cps,
                justify="center",
            ).grid(row=2, column=2, padx=4, pady=(0, 10))
        elif ad == "blok":
            ctk.CTkLabel(kart, text="CPS (1-100)").grid(
                row=2, column=1, sticky="w", padx=8, pady=(0, 10)
            )
            ctk.CTkEntry(
                kart,
                width=56,
                textvariable=self.blok_cps,
                justify="center",
            ).grid(row=2, column=2, padx=4, pady=(0, 10))
        else:
            ctk.CTkLabel(kart, text="Kılıç slotu").grid(
                row=2, column=1, sticky="w", padx=8, pady=(0, 10)
            )
            ctk.CTkEntry(
                kart,
                width=46,
                textvariable=self.kilic_slotu,
                justify="center",
            ).grid(row=2, column=2, padx=4, pady=(0, 10))
            ctk.CTkLabel(kart, text="Olta slotu").grid(
                row=2, column=3, sticky="w", padx=8, pady=(0, 10)
            )
            ctk.CTkEntry(
                kart,
                width=46,
                textvariable=self.olta_slotu,
                justify="center",
            ).grid(row=2, column=4, padx=4, pady=(0, 10))
            ctk.CTkLabel(kart, text="Gecikme ms").grid(
                row=3, column=1, sticky="w", padx=8, pady=(0, 10)
            )
            ctk.CTkEntry(
                kart,
                width=56,
                textvariable=self.olta_ms,
                justify="center",
            ).grid(row=3, column=2, padx=4, pady=(0, 10))

    def _makro_bitti(self, ad: str) -> None:
        self.acik[ad] = False
        self.durumlar[ad].configure(text="Kapalı", text_color=SIFIR)
        self.durum_motoru.durum.isim = ""
        if self.durum_motoru._son_hata:
            self._hata_metni.set(f"Makro durdu: {self.durum_motoru._son_hata}")

    def sayfa_goster(self, ad: str) -> None:
        self.pencere.after(0, lambda: self._sayfa_goster(ad))

    def _sayfa_goster(self, ad: str) -> None:
        for sayfa in self.sayfalar.values():
            sayfa.pack_forget()
        self.sayfalar[ad].pack(fill="both", expand=True)

    def tus_ata(self, ad: str) -> None:
        self.bekleyen = ad
        self.degistir(ad, False)
        self.butonlar[ad].configure(text="Bir tuşa bas (Esc: iptal)")

    def degistir(self, ad: str, durum: bool | None = None) -> None:
        yeni = not self.acik[ad] if durum is None else durum
        if yeni:
            for diger in self.acik:
                if diger != ad:
                    self.degistir(diger, False)
        self.acik[ad] = yeni
        self.durumlar[ad].configure(
            text="Açık" if yeni else "Kapalı",
            text_color=YAZILIM if yeni else SIFIR,
        )
        self.durum_motoru.durum.isim = ad if yeni else ""
        self.durum_motoru.ayarla(yeni)

        if ad == "olta" and yeni:
            gecikme = max(20, min(2000, self._ms_degeri(self.olta_ms.get())))
            self.pencere.after(
                int(gecikme + 1100),
                lambda: self._olta_turu_bitti(ad),
            )

    def _olta_turu_bitti(self, ad: str) -> None:
        if ad == "olta" and self.acik.get(ad):
            self.degistir(ad, False)

    def _klavye_basma(self, tus) -> None:
        metin = tus_metni(tus)
        if self.bekleyen:
            ad = self.bekleyen
            self.bekleyen = None
            if metin == "esc":
                self.pencere.after(0, lambda: self.butonlar[ad].configure(
                    text=f"Tuş: {self.tuslar[ad].upper()}"
                ))
                return
            self.tuslar[ad] = metin
            self.pencere.after(0, lambda: self.butonlar[ad].configure(
                text=f"Tuş: {metin.upper()}"
            ))
            return

        for ad, atanmis in self.tuslar.items():
            if metin == atanmis:
                if ad == "olta":
                    self.pencere.after(0, lambda ad=ad: self.degistir(ad, True))
                elif ad in ("muzik", "blok"):
                    self.pencere.after(0, lambda ad=ad: self.degistir(ad, True))

    def _klavye_birakma(self, tus) -> None:
        metin = tus_metni(tus)
        for ad in ("muzik", "blok"):
            if metin == self.tuslar[ad]:
                self.pencere.after(0, lambda ad=ad: self.degistir(ad, False))

    def _fare_basma(self, x, y, tus, basildi) -> None:
        buton = "left" if tus == mouse.Button.left else "right"
        if buton in ("left", "right") and self._fare_sinyalleri:
            beklenen = self._fare_sinyalleri[0]
            if beklenen == (buton, basildi):
                self._fare_sinyalleri.popleft()
                return
        if not basildi:
            metin = fare_tus_metni(tus)
            for ad in ("muzik", "blok"):
                if metin == self.tuslar[ad]:
                    self.pencere.after(0, lambda ad=ad: self.degistir(ad, False))
            return

        metin = fare_tus_metni(tus)
        if self.bekleyen:
            ad = self.bekleyen
            self.bekleyen = None
            self.tuslar[ad] = metin
            self.pencere.after(
                0,
                lambda: self.butonlar[ad].configure(text=f"Tuş: {metin.upper()}"),
            )
            return

        for ad, atanmis in self.tuslar.items():
            if metin == atanmis:
                if ad == "olta":
                    self.pencere.after(0, lambda ad=ad: self.degistir(ad, True))
                elif ad in ("muzik", "blok"):
                    self.pencere.after(0, lambda ad=ad: self.degistir(ad, True))

    def kapat(self) -> None:
        self.durum_motoru.kapat()
        try:
            self._dinleyici.stop()
        except Exception:
            pass
        try:
            self._fare_dinleyici.stop()
        except Exception:
            pass
        self.pencere.destroy()

    def calistir(self) -> None:
        self.pencere.mainloop()


if __name__ == "__main__":
    Uygulama().calistir()

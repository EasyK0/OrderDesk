"""Generate fictional, labelled customer emails for testing and for the demo inbox.

Every person, address, phone number and product here is made up. The message
shapes follow what a radiator shop's order desk really receives: shop order
notifications, orders and questions written by customers in Polish or English,
answers to earlier questions, replies with the shop's own text quoted below,
spam and messages sent to the wrong address. Noise is added on purpose:
missing Polish letters, lower case, typos, signatures, phone footers.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

MODELS = ["Vega", "Orion", "Lyra", "Nova", "Atlas", "Cirrus", "Polar", "Delta Line", "Sigma", "Fjord"]
SIZES = ["1140x500", "1200x500", "600x1000", "1380x430", "1800x600", "780x500", "1500x180", "900x400"]
COLOURS = {
    "White": ["white", "biały", "bialy", "biały RAL 9016"],
    "White Matt": ["white matt", "biały mat", "bialy mat"],
    "Black Matt": ["black matt", "czarny mat", "czarny matowy"],
    "Chrome": ["chrome", "chrom"],
    "Anthracite": ["anthracite", "antracyt"],
}
CONNECTIONS = ["bottom 50 mm", "side", "dolne środkowe 50 mm", "boczne", "SX", "dolne 50 mm"]
VALVES = ["Aqua Trio", "Aqua Duo", "Lumo Axial", "Lumo Angle"]
FIRST = ["Anna", "Jan", "Ewa", "Piotr", "Marta", "Tomasz", "Kasia", "Olek", "Laura", "Sam", "Alex", "Nina"]
LAST = ["Example", "Testowa", "Sample", "Przykładowa", "Demo", "Fikcyjny", "Placeholder", "Mock"]
CITIES = ["Demo City", "Przykładowo", "Testowo", "Sampleton", "Fikcyjnik"]
PAYMENTS = {
    "transfer": ["bank transfer", "przelew tradycyjny", "przelew bankowy", "Bank transfer"],
    "cod": ["cash on delivery", "za pobraniem", "pobranie", "Cash on delivery"],
    "paid": ["Przelewy24", "paid online", "płatność online", "card payment"],
}

SHOP_QUOTE_PL = (
    "\n\nW dniu {date} o 13:43 Northwind Radiators <orders@northwind-radiators.example> napisał:\n"
    "> Szanowni Państwo\n> Dziękujemy za dokonanie zakupów w naszym sklepie internetowym. W załączniku wysyłam "
    "zamówienie. Nowe zamówienie, numer zamówienia {no}. Sposób płatności: przelew. Proszę o potwierdzenie.\n"
    "> Grzejnik to nie wszystko, polecam zestaw zaworów. Czy mam dodać zawory? Wycena ile kosztuje dostawa?\n"
)
SHOP_QUOTE_EN = (
    "\n\nOn Tue, {date} at 13:43, Northwind Radiators <orders@northwind-radiators.example> wrote:\n"
    "> Dear Customer, your order is attached. New order no. {no}. Payment method: bank transfer.\n"
    "> Please confirm the order. Do you need a quote for valves? Which valves would you like?\n"
)


@dataclass
class Mail:
    category: str
    text: str
    commands: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    lang: str = "pl"


class Generator:
    def __init__(self, seed: int = 0):
        self.r = random.Random(seed)

    # small helpers -------------------------------------------------------
    def pick(self, items):
        return self.r.choice(items)

    def product(self) -> dict:
        canonical = self.pick(list(COLOURS))
        return {
            "model": self.pick(MODELS),
            "size": self.pick(SIZES),
            "colour": canonical,
            "colour_word": self.pick(COLOURS[canonical]),
            "connection": self.pick(CONNECTIONS),
            "qty": self.pick([1, 1, 1, 2, 3]),
        }

    def name(self) -> str:
        return f"{self.pick(FIRST)} {self.pick(LAST)}"

    def phone(self) -> str:
        return f"555 {self.r.randint(100, 999)} {self.r.randint(100, 999)}"

    def order_no(self) -> int:
        return self.r.randint(10000, 19999)

    def greet(self, lang: str) -> str:
        if lang == "pl":
            return self.pick(
                ["Dzień dobry,", "Dzień dobry.", "Witam,", "Dzien dobry", "Dzień dobry Panie Dawidzie,", ""]
            )
        return self.pick(["Hello,", "Hi,", "Good morning,", "Dear Sir or Madam,", ""])

    def sign(self, lang: str) -> str:
        bye = self.pick(
            ["Pozdrawiam", "Z poważaniem", "Dziękuję i pozdrawiam", "pozdr"]
            if lang == "pl"
            else ["Kind regards", "Thanks", "Best", "Regards"]
        )
        extra = self.pick(
            ["", "", f"\ntel. {self.phone()}", "\n\nWysłane z iPhone'a", "\n\nSent from my phone"]
        )
        return f"\n\n{bye}\n{self.name()}{extra}"

    def noise(self, text: str) -> str:
        roll = self.r.random()
        if roll < 0.2:  # no Polish letters, as typed on many phones
            table = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
            text = text.translate(table)
        elif roll < 0.3:
            text = text.lower()
        if self.r.random() < 0.15:  # one swapped-letter typo
            words = text.split(" ")
            i = self.r.randrange(len(words))
            w = words[i]
            if len(w) > 4:
                j = self.r.randrange(1, len(w) - 2)
                words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2 :]
            text = " ".join(words)
        return text

    def wrap(self, body: str, lang: str, quote: bool = False) -> str:
        text = f"{self.greet(lang)}\n\n{body}{self.sign(lang)}".strip()
        text = self.noise(text)
        if quote:
            tpl = SHOP_QUOTE_PL if lang == "pl" else SHOP_QUOTE_EN
            text += tpl.format(date=f"{self.r.randint(1, 28)}.10.2026", no=self.order_no())
        return text

    # message kinds -------------------------------------------------------
    def order(self) -> Mail:
        p, no = self.product(), self.order_no()
        payment = self.pick(list(PAYMENTS))
        pay_word = self.pick(PAYMENTS[payment])
        valve = self.pick(["", "", f"\n{self.pick(VALVES)} valve set, {p['colour_word']} - 1 pc"])
        lang = self.pick(["pl", "en"])
        if lang == "pl":
            text = (
                f"Temat: Nowe zamówienie nr {no}\n\nNumer zamówienia: {no}\n"
                f"Produkty: Grzejnik {p['model']} {p['size']} {p['colour_word']}, podłączenie {p['connection']} "
                f"- {p['qty']} szt.{valve}\nSposób płatności: {pay_word}\n"
                f"Adres dostawy: {self.name()}, ul. Przykładowa {self.r.randint(1, 99)}, {self.pick(CITIES)}\n"
                f"Telefon: {self.phone()}\nSuma: {self.r.randint(300, 6000)},00 zł"
            )
        else:
            text = (
                f"Subject: New order no. {no}\n\nYour shop received a new order.\nOrder number: {no}\n"
                f"Items ordered: {p['model']} radiator {p['size']} {p['colour_word']}, {p['connection']} "
                f"- {p['qty']} pc{valve}\nPayment method: {pay_word}\n"
                f"Shipping address: {self.name()}, {self.r.randint(1, 99)} Sample Street, {self.pick(CITIES)}\n"
                f"Subtotal: {self.r.randint(300, 6000)}.00 PLN"
            )
        return Mail("order", text, [payment], {**p, "order_no": no, "payment": payment}, lang)

    def order_request(self) -> Mail:
        p, lang = self.product(), self.pick(["pl", "en"])
        if lang == "pl":
            body = self.pick(
                [
                    "Chciałabym zamówić grzejnik {model} {size} w kolorze {colour_word}, podłączenie {connection}.",
                    "Chciałbym zamówić {qty} szt. grzejnika {model} {size}, kolor {colour_word}.",
                    "Zdecydowałem się na model {model} {size} {colour_word}. Proszę o przygotowanie zamówienia.",
                    "Zamawiam grzejnik {model} {size} {colour_word} z zaworami {valve}. Zapłacę przelewem.",
                    "Chcę zamówić {model} {size} w kolorze {colour_word}, podłączenie {connection}. Jak mam zapłacić?",
                ]
            )
        else:
            body = self.pick(
                [
                    "I would like to order the {model} radiator {size} in {colour_word}, {connection} connection.",
                    "We would like to order {qty} {model} radiators {size}, {colour_word}. Please prepare an order.",
                    "I'd like to order a {model} {size} {colour_word} with the {valve} valve set.",
                ]
            )
        body = body.format(**p, valve=self.pick(VALVES))
        return Mail("order_request", self.wrap(body, lang), [], p, lang)

    def confirmation(self) -> Mail:
        lang = self.pick(["pl", "en"])
        body = self.pick(
            [
                "Potwierdzam zamówienie, wszystko się zgadza.",
                "Potwierdzam.",
                "Wszystko się zgadza, potwierdzam zamówienie.",
                "Dziękuję, potwierdzam zamówienie nr {no}.",
                "Sprawdziłam, wszystko się zgadza. Potwierdzam.",
            ]
            if lang == "pl"
            else [
                "I confirm the order, everything is correct.",
                "Confirmed, everything is correct.",
                "All correct, please proceed.",
                "Yes, all good, go ahead with the order.",
            ]
        ).format(no=self.order_no())
        return Mail(
            "confirmation", self.wrap(body, lang, quote=self.r.random() < 0.6), ["confirmed"], {}, lang
        )

    def payment(self) -> Mail:
        lang = self.pick(["pl", "en"])
        body = self.pick(
            [
                "W załączniku przesyłam potwierdzenie przelewu.",
                "Zapłaciłam dzisiaj, potwierdzenie przelewu w załączniku.",
                "Wykonałem przelew za zamówienie {no}, potwierdzenie przelewu w załączniku.",
            ]
            if lang == "pl"
            else [
                "Please find the proof of payment attached.",
                "I made the transfer this morning, proof of transfer attached.",
                "Payment sent today for order {no}.",
            ]
        ).format(no=self.order_no())
        return Mail("payment", self.wrap(body, lang, quote=self.r.random() < 0.5), ["confirmed"], {}, lang)

    def details(self) -> Mail:
        lang = self.pick(["pl", "en"])
        side = self.pick(["lewa", "prawa"]) if lang == "pl" else self.pick(["left", "right"])
        fit = (
            self.pick(["alupex 16x2", "miedź 15 mm", "PEX 16x2"])
            if lang == "pl"
            else self.pick(["PEX 16x2", "copper 15 mm"])
        )
        body = self.pick(
            [
                "Rurka zasilająca {side}, złączki {fit}.",
                "Odpowiadam na pytania: zasilanie z lewej, złączki {fit}.",
                "Hydraulik mówi, że rurka zasilająca jest {side}, a złączki {fit}. Rurki wychodzą z podłogi.",
            ]
            if lang == "pl"
            else [
                "The supply pipe is the {side} one, fittings {fit}.",
                "Answers: supply is on the {side}, fittings {fit}.",
            ]
        ).format(side=side, fit=fit)
        return Mail(
            "details",
            self.wrap(body, lang, quote=self.r.random() < 0.6),
            [],
            {"side": side, "fit": fit},
            lang,
        )

    def quote(self) -> Mail:
        p, lang = self.product(), self.pick(["pl", "en"])
        body = self.pick(
            [
                "Proszę o wycenę grzejnika {model} {size} w kolorze {colour_word} z zaworami.",
                "Ile kosztuje {model} {size} {colour_word} z dostawą do {city}?",
                "Prosze o oferte na {qty} grzejniki do salonu 20 m2, kolor {colour_word}, zasilanie 55 stopni.",
                "Jaka cena za grzejnik {model} {size} w {colour_word} z grzałką? Proszę o wycenę.",
                "Remontuję łazienkę 6 m2, proszę o ofertę na grzejnik drabinkowy ok. {size}, kolor {colour_word}.",
            ]
            if lang == "pl"
            else [
                "Could you send me a quote for the {model} {size} in {colour_word} with valves?",
                "How much would {qty} {model} radiators {size} cost, delivered to {city}?",
                "Please send an offer for radiators for a 20 m2 living room, {colour_word}.",
            ]
        ).format(**p, city=self.pick(CITIES))
        return Mail("quote", self.wrap(body, lang), [], p, lang)

    def question(self) -> Mail:
        p, lang = self.product(), self.pick(["pl", "en"])
        body = self.pick(
            [
                "Czy grzejnik {model} {size} w kolorze {colour_word} jest dostępny od ręki?",
                "Jakie zawory pasują do podłączenia {connection}? Rurki wychodzą ze ściany.",
                "Czy do grzejnika {model} można dokupić grzałkę i czy wystarczy 300 W?",
                "Czym się różni kolor biały mat od zwykłego białego?",
                "Czy mają Państwo na stanie {model} {size}? Jaki jest czas oczekiwania?",
                "Czy jest możliwość podłączenia {model} jako grzejnik w pełni elektryczny?",
                "Proszę o rysunek techniczny grzejnika {model}, gdzie wychodzi przewód?",
            ]
            if lang == "pl"
            else [
                "Which valves fit a {connection} connection? My pipes come out of the wall.",
                "Is the {model} {size} available in {colour_word}? What is the lead time?",
                "What is the difference between the Aqua Trio and Aqua Duo valve sets?",
                "Do you ship to Germany?",
                "Can I add a heating element to the {model} later?",
            ]
        ).format(**p)
        return Mail("question", self.wrap(body, lang, quote=self.r.random() < 0.2), [], p, lang)

    def change(self) -> Mail:
        p, lang, no = self.product(), self.pick(["pl", "en"]), self.order_no()
        body = self.pick(
            [
                "Proszę zmienić kolor w zamówieniu {no} na {colour_word}.",
                "Proszę anulować moje zamówienie {no}.",
                "Pomyłka w zamówieniu {no}, chciałbym zmienić rozmiar na {size}.",
                "Rezygnuję z zamówienia {no}, proszę o zwrot pieniędzy.",
                "Podałem zły adres w zamówieniu {no}, proszę zmienić na ul. Testowa 5.",
            ]
            if lang == "pl"
            else [
                "Please change the colour in order {no} to {colour_word}.",
                "Please cancel my order {no}.",
                "I ordered the wrong size by mistake, I would like to change it to {size}.",
                "I gave the wrong delivery address in order {no}.",
            ]
        ).format(**p, no=no)
        return Mail("change", self.wrap(body, lang, quote=self.r.random() < 0.4), [], {"order_no": no}, lang)

    def complaint(self) -> Mail:
        p, lang = self.product(), self.pick(["pl", "en"])
        body = self.pick(
            [
                "Grzejnik {model} przyszedł uszkodzony, róg jest wgnieciony.",
                "Zawór cieknie po montażu, co mam zrobić?",
                "W paczce brakuje zestawu maskującego.",
                "Chciałbym złożyć reklamację grzałki, nie grzeje.",
            ]
            if lang == "pl"
            else [
                "The {model} radiator arrived damaged.",
                "The valve is leaking after installation.",
                "The heating element does not work.",
                "The cover set is missing from the parcel.",
            ]
        ).format(**p)
        return Mail("complaint", self.wrap(body, lang, quote=self.r.random() < 0.3), [], p, lang)

    def invoice(self) -> Mail:
        lang = self.pick(["pl", "en"])
        body = self.pick(
            [
                "Proszę o fakturę VAT na firmę, NIP 000-000-00-00.",
                "Czy mogę prosić o fakturę na firmę do zamówienia {no}?",
                "Na fakturze jest błąd w adresie, proszę o korektę faktury.",
            ]
            if lang == "pl"
            else [
                "Could you issue a VAT invoice for the company? Our VAT number is PL0000000000.",
                "Please correct the invoice for order {no}, the company name is wrong.",
            ]
        ).format(no=self.order_no())
        return Mail("invoice", self.wrap(body, lang), [], {}, lang)

    def spam(self) -> Mail:
        text = self.pick(
            [
                "Dear friend, you have won {n} bitcoin in our lottery! Click here to verify your account.",
                "Boost your sales with our chatbot! Book a free demo today. Unsubscribe at any time.",
                "We offer SEO and backlinks, first page of Google guaranteed. Click here: http://seo.example http://a.example http://b.example",
                "URGENT: your account has been suspended. Verify your account and confirm your password: http://login.example",
                "Witam, oferujemy pozycjonowanie stron. Darmowa wycena strony, kliknij tutaj!",
                "We are a factory of steel radiators in China, lowest price guaranteed, contact us on WhatsApp.",
                "Invoice INV-{n} overdue. Open the attached file immediately to avoid legal action.",
                "Congratulations, you have won a free iPhone! Claim your prize now: http://prize.example",
                "Pożyczka bez BIK, decyzja w 5 minut! Kliknij tutaj.",
                "Hello, I am a lawyer. An inheritance of USD {n},000,000 is waiting for you. Reply urgently.",
            ]
        ).format(n=self.r.randint(2, 99))
        return Mail("spam", text, [], {}, "en")

    def unclear(self) -> Mail:
        text = self.pick(
            [
                "ok",
                "Sent from my phone",
                "Hi Mark, are we still on for squash on Thursday?",
                "Proszę o kontakt telefoniczny.",
                "Thank you very much, have a nice day!",
                "Dziękuję bardzo, miłego dnia!",
                "?",
                "Please call me back.",
                "Can you recommend a good plumber?",
                "Test",
                "Dzwoniłem, ale nikt nie odebrał.",
                "See attached.",
            ]
        )
        return Mail("unclear", text, [], {}, "en")

    KINDS = [
        "order",
        "order_request",
        "confirmation",
        "payment",
        "details",
        "quote",
        "question",
        "change",
        "complaint",
        "invoice",
        "spam",
        "unclear",
    ]

    def any(self) -> Mail:
        return getattr(self, self.pick(self.KINDS))()

    def batch(self, n: int) -> list[Mail]:
        return [self.any() for _ in range(n)]

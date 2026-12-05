"""How a country writes and says things: numbers and money, dates and times, phone numbers, postcodes, addresses,
names, spelling. Each is a small frozen dataclass with sensible (mostly continental European) defaults and the
code that applies it; a Locale bundles one of each."""

import datetime as dt
import re
from collections import defaultdict
from dataclasses import dataclass, field

NEVER = re.compile(r"(?!)")  # a pattern that matches nothing: "not used in this locale"


@dataclass(frozen=True)
class NumberFormat:
    decimal: str = ","  # 3,5
    thousands: str = "."  # 1.250
    currency_symbol: str = "€"
    symbol_first: bool = True  # € 12,50 rather than 12,50 €
    symbol_space: bool = True  # "€ 12,50" rather than "€12,50"
    distance_unit: str = "km"

    def number(self, value: float, decimals: int = 0) -> str:
        """`value` written the local way: 1234.5 -> "1.234,5" (nl) or "1,234.5" (uk)."""
        text = f"{value:,.{decimals}f}"
        return text.translate(str.maketrans({",": self.thousands, ".": self.decimal}))

    def money(self, amount: float) -> str:
        """An amount with the currency symbol, two decimals: "€ 1.234,50" (nl), "£1,234.50" (uk)."""
        value = self.number(abs(amount), 2)
        space = " " if self.symbol_space else ""
        text = f"{self.currency_symbol}{space}{value}" if self.symbol_first else f"{value}{space}{self.currency_symbol}"
        return f"-{text}" if amount < 0 else text


@dataclass(frozen=True)
class DateFormat:
    months: tuple[str, ...] = ()  # January first
    weekdays: tuple[str, ...] = ()  # Monday first
    numeric: str = "{d:02}-{m:02}-{y}"  # 05-12-2026; fields d, m, y
    long: str = "{weekday} {d} {month} {y}"  # zaterdag 5 december 2026; also {month}, {weekday}
    clock_24h: bool = True
    am_pm: tuple[str, str] = ("am", "pm")
    first_weekday: int = 0  # 0 = Monday (ISO); 6 = Sunday
    timezone: str = "Europe/Amsterdam"

    def date(self, day: dt.date, long: bool = False) -> str:
        if not long or not self.months:
            return self.numeric.format(d=day.day, m=day.month, y=day.year)
        weekday = self.weekdays[day.weekday()] if self.weekdays else ""
        text = self.long.format(d=day.day, m=day.month, y=day.year, month=self.months[day.month - 1], weekday=weekday)
        return text.strip()

    def time(self, moment: dt.time) -> str:
        if self.clock_24h:
            return f"{moment.hour:02}:{moment.minute:02}"
        hour = moment.hour % 12 or 12
        return f"{hour}:{moment.minute:02} {self.am_pm[moment.hour >= 12]}"


@dataclass(frozen=True)
class PhoneFormat:
    country_code: str = ""  # e.g. "31"; national numbers start with the trunk prefix instead
    national: re.Pattern = NEVER  # a complete national (or +cc) number, separators removed
    trunk_prefix: str = "0"  # a national number starts with this
    national_length: int = 0  # digits in a national number, trunk prefix included; 0 = no fixed length
    international_prefix: str = "00"  # dialled before a country code instead of +
    emergency: tuple[str, ...] = ("112",)
    # How a national number is read aloud, by its first digits: ("07", (5, 3, 3)) reads 07700 900 123. A number that
    # matches no prefix (or not the group lengths) is read in pairs.
    spoken_groups: tuple[tuple[str, tuple[int, ...]], ...] = ()

    def groups_for(self, digits: str) -> tuple[int, ...] | None:
        """The group lengths to read `digits` in, or None for pairs."""
        for prefix, groups in self.spoken_groups:
            if digits.startswith(prefix) and sum(groups) == len(digits):
                return groups
        return None


@dataclass(frozen=True)
class Postcode:
    valid: re.Pattern = NEVER  # a postcode as normalize() writes it
    example: str = ""
    space_at: int = 0  # where normalize() puts the space: from the start if > 0, from the end if < 0; 0 = none

    def normalize(self, raw: str) -> str | None:
        """The postcode in its standard form ("1234ab" -> "1234 AB", "sw1a1aa" -> "SW1A 1AA"), or None if it isn't
        one."""
        text = re.sub(r"[\s-]", "", raw).upper()
        if self.space_at and len(text) > abs(self.space_at):
            text = f"{text[: self.space_at]} {text[self.space_at :]}"
        return text if self.valid.fullmatch(text) else None


@dataclass(frozen=True)
class AddressFormat:
    """The lines of a postal address, as templates over the fields: street, house_number, addition (12A, 12-2),
    building, flat, locality, postcode, city, region. A line whose fields are all empty is left out."""

    lines: tuple[str, ...] = ("{street} {house_number}{addition}", "{postcode} {city}")
    required: tuple[str, ...] = ("street", "house_number", "postcode", "city")

    def format(self, fields: dict[str, str]) -> str:
        values = defaultdict(str, {k: v.strip() for k, v in fields.items() if v})
        out = []
        for template in self.lines:
            names = re.findall(r"{(\w+)}", template)
            if any(values[name] for name in names):
                out.append(re.sub(r"(?<=\S) +$", "", template.format_map(values)).strip())
        return "\n".join(out)

    def missing(self, fields: dict[str, str]) -> list[str]:
        """The required fields that are empty: what still has to be asked."""
        return [name for name in self.required if not (fields.get(name) or "").strip()]


@dataclass(frozen=True)
class NameFormat:
    # Surname particles ("van", "de"): lower case after a given name, capitalised when the surname stands alone
    particles: tuple[str, ...] = ()
    honorifics: tuple[str, ...] = ()  # forms of address before a surname: "meneer", "Mrs"
    given_first: bool = True  # "Willem van Asperen", not "Van Asperen Willem"

    def tidy(self, full_name: str) -> str:
        """A full name with particles in their local case: "Bill Van Asperen" -> "Bill van Asperen" (nl)."""
        words = full_name.split()
        if not self.particles or len(words) < 3:
            return full_name.strip()
        out = [words[0]]
        in_particles = True
        for word in words[1:-1]:
            in_particles = in_particles and word.lower() in self.particles
            out.append(word.lower() if in_particles else word)
        return " ".join([*out, words[-1]])

    def surname_alone(self, surname: str) -> str:
        """A surname without a given name: "van Asperen" -> "Van Asperen" (nl)."""
        surname = surname.strip()
        return surname[:1].upper() + surname[1:]


@dataclass(frozen=True)
class SpellingAlphabet:
    words: dict[str, str] = field(default_factory=dict)  # "A" -> "Anton"
    template: str = "{letter} as in {word}"

    def spell(self, text: str) -> str:
        """Letters spelled for the phone: "AB" -> "A van Anton, B van Bernard"; digits and others as they are."""
        parts = []
        for char in text.upper():
            if char.isspace():
                continue
            word = self.words.get(char)
            parts.append(self.template.format(letter=char, word=word) if word else char)
        return ", ".join(parts)

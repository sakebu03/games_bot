import re
import io
import os
from urllib.parse import urlparse
from typing import Optional, Dict

import discord
from discord.ext import commands

import matplotlib
matplotlib.use("Agg")  # tryb bez okienek (do VPS/serwerów)
import matplotlib.pyplot as plt

# ===========================
#   KONFIGURACJA
# ===========================

# Token pobierany ze zmiennej środowiskowej (Railway → Variables → DISCORD_TOKEN)
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

ROLE_PREFIX = "🎮 "  # wszystkie role od bota wyglądają np. "🎮 Valorant"
GAME_ROLES_CHANNEL_NAME = "rangi-gier"
STATS_CHANNEL_NAME = "statystyki-gier"

# Domeny, które akceptujemy jako "strony z gier"
ALLOWED_DOMAINS = {
    # Sklepy
    "store.steampowered.com",
    "epicgames.com",
    "www.epicgames.com",
    "gog.com",
    "www.gog.com",

    # League of Legends
    "leagueoflegends.com",
    "www.leagueoflegends.com",

    # Valorant
    "playvalorant.com",
    "www.playvalorant.com",

    # Fortnite
    "fortnite.com",
    "www.fortnite.com",

    # Blizzard / Battle.net
    "playoverwatch.com",
    "diablo4.blizzard.com",
    "battle.net",
    "www.battle.net",

    # Riot Games
    "riotgames.com",
    "www.riotgames.com",
}

# Mapowanie domen → nazwa gry
DOMAIN_TO_GAME: Dict[str, str] = {
    "leagueoflegends.com": "League of Legends",
    "www.leagueoflegends.com": "League of Legends",

    "playvalorant.com": "Valorant",
    "www.playvalorant.com": "Valorant",

    "fortnite.com": "Fortnite",
    "www.fortnite.com": "Fortnite",

    "playoverwatch.com": "Overwatch",

    "battle.net": "Battle.net",
    "www.battle.net": "Battle.net",

    "riotgames.com": "Riot Games",
    "www.riotgames.com": "Riot Games",
}

# ===========================
#   POMOCNICZE FUNKCJE
# ===========================

def extract_first_url(text: str) -> Optional[str]:
    """Wyciąga pierwszy URL z tekstu, jeśli jest."""
    match = re.search(r'(https?://\S+)', text)
    return match.group(1) if match else None


def is_allowed_domain(url: str) -> bool:
    """Sprawdza, czy domena linku jest na liście dozwolonych."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return host in ALLOWED_DOMAINS
    except Exception:
        return False


def get_game_name_from_domain(url: str) -> Optional[str]:
    """Zwraca nazwę gry na podstawie samej domeny (LoL, Valorant, Fortnite...)."""
    host = (urlparse(url).hostname or "").lower()
    return DOMAIN_TO_GAME.get(host)


def get_game_name_from_steam(url: str) -> Optional[str]:
    """
    Uproszczone parsowanie Steama:
    https://store.steampowered.com/app/292030/The_Witcher_3_Wild_Hunt/
    -> 'The Witcher 3 Wild Hunt'
    """
    parsed = urlparse(url)
    path = parsed.path
    parts = [p for p in path.split("/") if p]

    # oczekujemy: app / ID / NAZWA
    if len(parts) >= 3 and parts[0] == "app":
        slug = parts[2]  # The_Witcher_3_Wild_Hunt
        name = slug.replace("_", " ").replace("-", " ").strip()
        return name or None

    return None


def get_game_name_from_url(url: str) -> Optional[str]:
    """
    Próbuje wyciągnąć nazwę gry z linka:
    - najpierw mapowanie domen (LoL / Valorant / Fortnite...)
    - jeśli Steam, parsuje z URL
    """
    host = (urlparse(url).hostname or "").lower()

    # Najpierw domeny typu LoL / Valorant / Fortnite
    if host in DOMAIN_TO_GAME:
        return DOMAIN_TO_GAME[host]

    # Steam
    if host == "store.steampowered.com":
        name = get_game_name_from_steam(url)
        if name:
            return name

    # Można rozszerzyć o Epic / GOG przez API albo slug
    return None


async def ensure_channel(guild: discord.Guild, name: str) -> discord.TextChannel:
    """
    Szuka kanału tekstowego o danej nazwie, a jeśli nie ma – tworzy.
    """
    existing = discord.utils.get(guild.text_channels, name=name)
    if existing:
        return existing
    return await guild.create_text_channel(name)


def generate_game_stats_chart(data: Dict[str, int]) -> io.BytesIO:
    """
    Tworzy wykres słupkowy z dict: {nazwa_gry: liczba_osób}
    Zwraca BytesIO z obrazkiem PNG.
    """
    items = sorted(data.items(), key=lambda x: x[1], reverse=True)
    games = [k for k, v in items]
    counts = [v for k, v in items]

    plt.figure(figsize=(max(4, len(games) * 0.6), 4))
    plt.bar(games, counts)
    plt.xticks(rotation=45, ha="right")
    plt.ylabel("Liczba osób z rangą gry")
    plt.tight_layout()

    buffer = io.BytesIO()
    plt.savefig(buffer, format="png")
    buffer.seek(0)
    plt.close()

    return buffer


# ===========================
#   KONFIG BOTA
# ===========================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)


# ===========================
#   ZDARZENIA
# ===========================

@bot.event
async def on_ready():
    print(f"Zalogowano jako {bot.user} (ID: {bot.user.id})")
    print("------")
    # Upewnij się, że na wszystkich serwerach są kanały
    for guild in bot.guilds:
        await ensure_channel(guild, GAME_ROLES_CHANNEL_NAME)
        await ensure_channel(guild, STATS_CHANNEL_NAME)


@bot.event
async def on_guild_join(guild: discord.Guild):
    # Tworzymy wymagane kanały po dołączeniu na nowy serwer
    await ensure_channel(guild, GAME_ROLES_CHANNEL_NAME)
    await ensure_channel(guild, STATS_CHANNEL_NAME)


@bot.event
async def on_message(message: discord.Message):
    # Ignoruj własne wiadomości
    if message.author == bot.user:
        return

    # Najpierw pozwól commands działać (jakbyś kiedyś dodał komendy)
    await bot.process_commands(message)

    # Obsługa zdobywania ról TYLKO na kanale #rangi-gier i TYLKO z komendą !gra
    if (
        isinstance(message.channel, discord.TextChannel)
        and message.channel.name == GAME_ROLES_CHANNEL_NAME
        and message.content.startswith("!gra")
    ):
        await handle_game_role_message(message)


# ===========================
#   LOGIKA RÓL Z GIER
# ===========================

async def handle_game_role_message(message: discord.Message):
    """
    Obsługuje komendę:
    !gra <link_do_gry>

    Przykład:
    !gra https://www.playvalorant.com/
    """
    url = extract_first_url(message.content)
    if not url:
        await message.reply("Użyj: `!gra <link_do_gry>`\nNp.: `!gra https://www.playvalorant.com/`")
        return

    if not is_allowed_domain(url):
        await message.reply(
            "Ten link nie wygląda na stronę z grą z zaufanej domeny.\n"
            "Obsługuję m.in.: Steam, Epic, GOG, League of Legends, Valorant, Fortnite."
        )
        return

    game_name = get_game_name_from_url(url)
    if not game_name:
        await message.reply(
            "Nie udało się odczytać nazwy gry z tego linku.\n"
            "Spróbuj prostszy link (bez dziwnych parametrów) albo link ze Steama / oficjalnej strony gry."
        )
        return

    role_name = f"{ROLE_PREFIX}{game_name}"

    guild = message.guild
    assert guild is not None

    # Szukamy istniejącej roli – jeśli jest, NIE tworzymy duplikatu
    existing_role = discord.utils.find(
        lambda r: r.name.lower() == role_name.lower(),
        guild.roles
    )

    if existing_role is None:
        # Tworzymy nową rolę BEZ uprawnień admina
        try:
            existing_role = await guild.create_role(
                name=role_name,
                permissions=discord.Permissions.none(),
                mentionable=True
            )
        except discord.Forbidden:
            await message.reply("Nie mam uprawnień do tworzenia ról na tym serwerze.")
            return

    # Nadajemy rolę użytkownikowi (bez duplikowania)
    member = message.author
    if isinstance(member, discord.Member):
        if existing_role in member.roles:
            await message.reply(f"Masz już rangę: {existing_role.mention}")
        else:
            try:
                await member.add_roles(existing_role, reason="Rola gry z linka")
                await message.reply(f"✅ Dodano Ci rangę: {existing_role.mention}")
            except discord.Forbidden:
                await message.reply("Nie mam uprawnień do nadawania ról na tym serwerze.")
                return
    else:
        await message.reply("Nie udało się pobrać informacji o użytkowniku.")
        return

    # Po nadaniu rangi OD RAZU odświeżamy wykres statystyk
    await update_game_stats_for_guild(guild)


async def update_game_stats_for_guild(guild: discord.Guild):
    """
    Liczy, ile osób ma role z gier (ROLE_PREFIX),
    generuje wykres i wrzuca go na #statystyki-gier.
    """
    stats_channel = await ensure_channel(guild, STATS_CHANNEL_NAME)

    # Zbieramy role gier i liczymy, ilu członków ma każdą z nich
    game_roles = [r for r in guild.roles if r.name.startswith(ROLE_PREFIX)]
    data: Dict[str, int] = {}

    for role in game_roles:
        game_name = role.name[len(ROLE_PREFIX):].strip()
        count = sum(1 for m in guild.members if role in m.roles)
        if count > 0:
            data[game_name] = count

    if not data:
        await stats_channel.send("Na razie nikt nie ma żadnych ról z grami. 😴")
        return

    buffer = generate_game_stats_chart(data)

    file = discord.File(fp=buffer, filename="game_stats.png")
    description_lines = [
        f"**{name}** – {count} osób"
        for name, count in sorted(data.items(), key=lambda x: x[1], reverse=True)
    ]
    description = "Aktualne statystyki gier na serwerze:\n" + "\n".join(description_lines)

    await stats_channel.send(content=description, file=file)


# ===========================
#   START BOTA
# ===========================

if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("❌ Brak zmiennej środowiskowej DISCORD_TOKEN!")
    else:
        bot.run(DISCORD_TOKEN)

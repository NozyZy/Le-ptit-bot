# Le-ptit-bot

The best discord python bot :100:

<img src="https://cdn.discordapp.com/avatars/653563141002756106/5e2ef5faf8773b5216aca6b8923ea87a.webp" width="400"/>

## What is Le ptit bot

This is a discord chatbot, made in Python, that reacts to some message, and can do a few things useful.

It is open to everyone, to use and modify it.

-> [Invite link](https://discord.com/oauth2/authorize?client_id=653563141002756106&scope=bot&permissions=309305011264)

## How to contribute

You need **Python 3.12 or newer**. The dependencies and their versions are listed in [`requirements.txt`](requirements.txt).

1. Fork this repository (<https://github.com/NozyZy/Le-ptit-bot/fork>), clone your fork, then install the dependencies:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

2. Create a `.env` file with the token of your own Discord bot, and never commit it. All the *Privileged Gateway Intents* must be enabled in the [Discord developer portal](https://discord.com/developers/applications).

```ini
DEVELOPMENT_TOKEN=your_token
```

3. Start the bot in development mode. Without `--dev`, it uses `PRODUCTION_TOKEN` instead.

```bash
python bot.py --dev
```

4. Make your changes. Here is where things are:

| File | Content |
| --- | --- |
| `bot.py` | Starting point: configuration, errors, loading of the cogs |
| `cogs/reactions.py` | Reactions to messages |
| `cogs/moderation.py` | Administration commands (`--clear`, `/ban`, `/collecte`...) |
| `cogs/outils.py` | Useful commands (`--calcul`, `--poll`, `--crypt`...) |
| `cogs/fun.py` | Small games, memes and random pictures |
| `cogs/puissance4.py`, `cogs/quidenous.py`, `cogs/amitie.py` | Games |
| `cogs/pokemon_starter.py` | Pokémon starters: levels, evolutions, fights |
| `cogs/pokedex.py` | `/pokedex`, `/badges`, `/badge_leaderboard` |
| `cogs/echange.py`, `cogs/profil.py` | `/echange` (Pokédex duplicates), `/profil` |
| `cogs/meteo.py`, `cogs/rappels.py`, `cogs/anniversaire.py` | `/meteo`, `/rappel`, `/rappels`, `/anniversaire` |
| `meteo.py` | Weather requests, and effect of the weather on Pokémon fights |
| `pokedex_logic.py` | Pokédex, badge and trade rules, without any Discord code |
| `config.py` | Invite link and permissions, owner |
| `dico.py` | Dictionary of the bot and its privacy rules |
| `storage.py` | Safe file writes |
| `fonctions.py` | Small helper functions |
| `txt/`, `database/` | Words, sentences and Pokémon data |
| `shared.py` | Objects shared by several cogs |
| `tests/` | Unit tests |

### Add a reaction

Reactions are in the `handle_message(bot, message)` function of `cogs/reactions.py`:

- `channel` is the channel of the message, use `await channel.send(text)` to answer
- `MESSAGE` is the content of the message in lowercase, use `message.content` if you want to match the case
- `rdnb` is a random integer between 1 and 5, used to make a reaction happen only sometimes (ex: `if rdnb > 3` => 2/5 chance to happen)

```python
if MESSAGE.startswith("quoi"):
    reponses = ["feur", "hein ?", "nan laisse", "oublie", "rien"]
    await channel.send(random.choice(reponses))
```

### Add a command

Write it in the cog that suits it best. The prefix is `--`, so this command is called with `--hello`:

```python
@commands.command()
async def hello(ctx):
    await ctx.send("Salut !")
```

Then add it to the list in the `setup(bot)` function at the end of the file. For a slash command, use `@app_commands.command(name="...", description="...")` and `bot.tree.add_command(...)`. In development mode, slash commands are available immediately on all the servers of your bot.

Never call something slow (network, big computation) directly: it freezes the whole bot. Use `await asyncio.to_thread(requests.get, url, timeout=5)` instead.

Be creative, and don't be afraid to add things in English, even if the bot is first made for French users: mixing is good!

### Test and share

```bash
python -m unittest discover -s tests
```

The tests also run on every push and pull request. When you're done, open a pull request to the `main` branch, and hope I'll accept your changes (I'm sure you'll do good stuff that I'll approve!)

## Privacy

The bot learns words from messages to fill its dictionary, used by a few games. A word is only saved once two different people have used it, without any link to them, and never from private messages. The administrators of a server can turn this off with `/collecte`.

Reminders are deleted once sent. A birthday is only a day and a month, never shown to anyone else. Another member can register yours: `/anniversaire oublier` deletes it and prevents anyone from adding it again. The cities asked to `/meteo` are sent to [Open-Meteo](https://open-meteo.com/) but never saved.

## Stats

![Alt](https://repobeats.axiom.co/api/embed/23ce08364d0ca8426839d99f6e17ddb66e7381ee.svg "Repobeats analytics image")

## ENJOY

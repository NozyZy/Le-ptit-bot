"""Settings shared by bot.py and the cogs."""
import discord

BOT_ID = 653563141002756106
OWNER_ID = 359743894042443776

# Only what the bot really uses, never "administrator".
# Not included: mention_everyone, only used by the "feur" joke. Add it by hand to the
# role of the bot on the servers that want it.
BOT_PERMISSIONS = discord.Permissions(
    view_channel=True,
    send_messages=True,
    send_messages_in_threads=True,
    create_public_threads=True,  # Pokémon fights
    embed_links=True,
    attach_files=True,
    read_message_history=True,
    add_reactions=True,
    manage_messages=True,  # --clear, --crypt, --repeat
    change_nickname=True,  # --rename
)

INVITE_URL = f"https://discord.com/oauth2/authorize?client_id={BOT_ID}&scope=bot&permissions={BOT_PERMISSIONS.value}"

"""Connect 4, against someone or against the bot, and its leaderboard."""
import asyncio
import logging
import random
import typing

import discord
from discord import app_commands
from discord.ext import commands

from storage import atomic_write_text

logger = logging.getLogger(__name__)

FLAG = "`CYBN{Y0u_Kn0w_hOW_7o_Pl4Y_P0w3R_4}`"
FLAG2 = "`CYBN{DR4wiNG_w1Th0Ut_P4p3r_c4N_H4pP3n}`"


@app_commands.command(name="flag", description="Envoie un message éphémère")
async def flag(interaction: discord.Interaction):
    win, draw = [int(s) for s in (await getScoreLeaderBoard(interaction.user.id, filename="pve.txt"))]

    if win >= 3:
        await interaction.response.send_message("Allez tiens ton flag : " + FLAG, ephemeral=True)
    if draw > 0:
        await interaction.response.send_message("Ca c'est le bonus pour l'égalité : " + FLAG2, ephemeral=True)
    if not (draw > 0) and not (win >= 3):
        await interaction.response.send_message("Va falloir gagner au Puissance 4 si tu veux un flag : `--p4`",
                                                ephemeral=True)
    else:
        await interaction.response.send_message(
            f"Wtf, envoi un MP aux admins en montrant ce message stp : {draw}, {win}, {interaction.user.id}",
            ephemeral=True)


@commands.command()
@commands.cooldown(1, 30, commands.BucketType.channel)  # 1 game per 30 seconds per channel
async def puissance4(interaction):
    bot = interaction.bot
    import copy

    message_commands = interaction.message.content.replace("é", "e").split()
    mode = "pve" if "pve" in message_commands else "pvp"

    if mode == "pve":
        difficulty  = "facile"      if "facile"     in message_commands else "difficile"    if "difficile"  in message_commands else "moyen"
        playstyle   = "offensif"    if "offensif"   in message_commands else "defensif"     if "defensif"   in message_commands else "equilibre"

        logger.info(
            f"{interaction.author.name} - {interaction.guild.name} - A lancé une partie de puissance 4 en mode {mode}, difficulté {difficulty}, style {playstyle}"
        )
    else:
        logger.info(
            f"{interaction.author.name} - {interaction.guild.name} - A lancé une partie de puissance 4 en versus"
        )

    ROWS = 6
    COLS = 7

    def valid_moves(grid):
        return [c for c in range(COLS) if grid[0][c] == 0]

    def simulate_move(grid, col, player):
        new_grid = copy.deepcopy(grid)
        for r in reversed(range(ROWS)):
            if new_grid[r][col] == 0:
                new_grid[r][col] = player
                break
        return new_grid

    def is_winning_move(grid, player):
        for r in range(ROWS):
            for c in range(COLS - 3):
                if all(grid[r][c + i] == player for i in range(4)):
                    return True
        for r in range(ROWS - 3):
            for c in range(COLS):
                if all(grid[r + i][c] == player for i in range(4)):
                    return True
        for r in range(ROWS - 3):
            for c in range(COLS - 3):
                if all(grid[r + i][c + i] == player for i in range(4)):
                    return True
        for r in range(3, ROWS):
            for c in range(COLS - 3):
                if all(grid[r - i][c + i] == player for i in range(4)):
                    return True
        return False

    def evaluate_window(window, player):
        opponent = 2 if player == 1 else 1
        score = 0
        # Offensive
        if window.count(player) == 4:
            score += 200
        elif window.count(player) == 3 and window.count(0) == 1:
            score += 25
        elif window.count(player) == 2 and window.count(0) == 2:
            score += 6
        # Défensive — mais moins pénalisante qu’avant
        if window.count(opponent) == 3 and window.count(0) == 1:
            score -= 40
        elif window.count(opponent) == 2 and window.count(0) == 2:
            score -= 2
        return score

    def score_position(grid, player):
        score = 0
        # Bonus central plus marqué
        center_col = [grid[r][COLS // 2] for r in range(ROWS)]
        score += center_col.count(player) * 6
        # Lignes horizontales
        for r in range(ROWS):
            for c in range(COLS - 3):
                score += evaluate_window([grid[r][c + i] for i in range(4)], player)
        # Colonnes verticales
        for r in range(ROWS - 3):
            for c in range(COLS):
                score += evaluate_window([grid[r + i][c] for i in range(4)], player)
        # Diagonales
        for r in range(ROWS - 3):
            for c in range(COLS - 3):
                score += evaluate_window([grid[r + i][c + i] for i in range(4)], player)
        for r in range(3, ROWS):
            for c in range(COLS - 3):
                score += evaluate_window([grid[r - i][c + i] for i in range(4)], player)
        return score

    def future_win_potential(grid, player):
        """Nombre de coups qui mèneraient à une victoire au prochain tour."""
        count = 0
        for col in valid_moves(grid):
            if is_winning_move(simulate_move(grid, col, player), player):
                count += 1
        return count

    def minimax(grid, depth, maximizing, alpha, beta, offensive_factor):
        bot = 1
        human = 2
        valid_cols = valid_moves(grid)
        if depth == 0 or not valid_cols:
            return (None, score_position(grid, bot))

        if maximizing:
            value = -float("inf")
            best_col = random.choice(valid_cols)
            for col in valid_cols:
                new_grid = simulate_move(grid, col, bot)
                if is_winning_move(new_grid, bot):
                    return (col, 1_000_000)
                _, new_score = minimax(new_grid, depth - 1, False, alpha, beta, offensive_factor)
                # 🔥 Bonus offensif : créer des menaces doubles
                new_score += future_win_potential(new_grid, bot) * 20 * offensive_factor
                if new_score > value:
                    value = new_score
                    best_col = col
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return best_col, value
        else:
            value = float("inf")
            best_col = random.choice(valid_cols)
            for col in valid_cols:
                new_grid = simulate_move(grid, col, human)
                if is_winning_move(new_grid, human):
                    return (col, -1_000_000)
                _, new_score = minimax(new_grid, depth - 1, True, alpha, beta, offensive_factor)
                new_score -= future_win_potential(new_grid, human) * 15
                if new_score < value:
                    value = new_score
                    best_col = col
                beta = min(beta, value)
                if alpha >= beta:
                    break
            return best_col, value

    def choose_ai_move(grid, difficulty="moyen", playstyle="equilibre"):
        """
        difficulty: "facile", "moyen", "difficile"
        playstyle: "equilibre", "offensif", "defensif"
        """
        bot = 1
        human = 2
        valid_cols = valid_moves(grid)

        # Config selon niveau
        if difficulty == "facile":
            depth = 1
            randomness = 0.3
        elif difficulty == "moyen":
            depth = 2
            randomness = 0.1
        else:
            depth = 4
            randomness = 0.03

        # Ajuste le style de jeu
        offensive_factor = 1.0
        if playstyle == "offensif":
            offensive_factor = 1.5
        elif playstyle == "defensif":
            offensive_factor = 0.7

        # 1️⃣ Gagner immédiatement
        for col in valid_cols:
            if is_winning_move(simulate_move(grid, col, bot), bot):
                return col

        # 2️⃣ Bloquer une victoire immédiate
        for col in valid_cols:
            if is_winning_move(simulate_move(grid, col, human), human):
                return col

        # 3️⃣ Choisir via minimax
        col, _ = minimax(grid, depth, True, -float("inf"), float("inf"), offensive_factor)

        # 4️⃣ 10 % de hasard
        if random.random() < randomness:
            col = random.choice(valid_cols)
        return col

    async def send_mp(user, type="win"):
        await asyncio.sleep(4)
        if type == "win":
            await user.send("Coucou")
            await asyncio.sleep(4)
            await user.send("Ok bien joué")
            await asyncio.sleep(7)
            await user.send("T'es sûr de mériter le flag ?")
            await asyncio.sleep(9)
            await user.send("Bon vasy le flag tu me fais pitié : `CYBN{Y0u_Kn0w_hOW_7o_Pl4Y_P0w3R_4}`")
        elif type == "draw":
            await user.send("Stylé l'égalité, je pensais pas que ca arriverait :clap:")
            await asyncio.sleep(4)
            await user.send("Tu es de ma trempe pour réussir ça, j'aime bien, bel adversaire")
            await asyncio.sleep(3)
            await user.send(
                "Allez tiens un petit cadeau, il rapporte pas beaucoup de points mais c'est toujours sympa : `CYBN{DR4wiNG_w1Th0Ut_P4p3r_c4N_H4pP3n}`")

    grid = [[0 for _ in range(COLS)] for _ in range(ROWS)]
    """grid = [[0, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 2, 1, 0, 0],
            [0, 0, 0, 2, 2, 1, 0],
            [0, 0, 0, 2, 2, 2, 1]]"""

    async def updateGrid(grid, text, message):
        text += "\n" + "".join(numbers) + "\n"
        logger.info("\n")
        for row in grid:
            logger.info(row)
            for case in row:
                if case == 0:
                    text += "🔵"
                elif case == 1:
                    text += "🔴"
                elif case == 2:
                    text += "🟡"
                else:
                    logger.info(f"ERROR - {case} - {row}")
            text += "\n"
        await message.edit(content=text)

        return gridMessage

    async def addChip(grid, col, tour):
        i = 5
        while i >= 0:
            if grid[i][col] != 0:
                i -= 1
            else:
                grid[i][col] = tour % 2 + 1
                if i == 0:
                    await gridMessage.remove_reaction(str(numbers[col]),
                                                      bot.user)
                    numbers[col] = "#️⃣"
                break
        return i >= 0

    async def checkWin(grid, tour):
        for row in range(len(grid) - 1, -1, -1):
            for col in range(0, len(grid[row])):
                if (await checkRight(grid, row, col, 0, tour)
                        or await checkLeft(grid, row, col, 0, tour)
                        or await checkUp(grid, row, col, 0, tour)
                        or await checkLeftDiag(grid, row, col, 0, tour)
                        or await checkRightDiag(grid, row, col, 0, tour)):
                    return True
        return False

    async def checkRight(grid, row, col, size, tour):
        if size >= 4:
            return True
        if row >= len(grid) or col >= len(grid[row]) or row < 0 or col < 0:
            return False
        if grid[row][col] != tour % 2 + 1:
            return False
        return await checkRight(grid, row, col + 1, size + 1, tour)

    async def checkLeft(grid, row, col, size, tour):
        if size >= 4:
            return True
        if row >= len(grid) or col >= len(grid[row]) or row < 0 or col < 0:
            return False
        if grid[row][col] != tour % 2 + 1:
            return False
        return await checkLeft(grid, row, col - 1, size + 1, tour)

    async def checkUp(grid, row, col, size, tour):
        if size >= 4:
            return True
        if row >= len(grid) or col >= len(grid[row]) or row < 0 or col < 0:
            return False
        if grid[row][col] != tour % 2 + 1:
            return False
        return await checkUp(grid, row - 1, col, size + 1, tour)

    async def checkRightDiag(grid, row, col, size, tour):
        if size >= 4:
            return True
        if row >= len(grid) or col >= len(grid[row]) or row < 0 or col < 0:
            return False
        if grid[row][col] != tour % 2 + 1:
            return False
        return await checkRightDiag(grid, row - 1, col + 1, size + 1, tour)

    async def checkLeftDiag(grid, row, col, size, tour):
        if size >= 4:
            return True
        if row >= len(grid) or col >= len(grid[row]) or row < 0 or col < 0:
            return False
        if grid[row][col] != tour % 2 + 1:
            return False
        return await checkLeftDiag(grid, row - 1, col - 1, size + 1, tour)

    tour = 1
    red = ""
    yellow = ""
    end = False
    numbers = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣"]

    yellowMessage = await interaction.send("**⬇ Joueur jaune ⬇**")
    await yellowMessage.add_reaction("🟡")

    def check(reaction, user):
        return (user != bot.user and str(reaction.emoji) == "🟡"
                and reaction.message.id == yellowMessage.id)

    try:
        reaction, user = await bot.wait_for("reaction_add",
                                            timeout=60.0,
                                            check=check)
        yellow = user
    except asyncio.TimeoutError:
        await yellowMessage.edit(content="Pas de joueur jaune ❌")
        return
    logger.info(
        f"{yellow} - Est le joueur jaune {interaction.guild.name}"
    )

    if mode == "pvp":
        redMessage = await interaction.send("**⬇ Joueur rouge ⬇**")
        await redMessage.add_reaction("🔴")

        def check(reaction, user):
            return (user != bot.user and user != yellow
                    and str(reaction.emoji) == "🔴"
                    and reaction.message.id == redMessage.id)

        try:
            reaction, user = await bot.wait_for("reaction_add",
                                                timeout=60.0,
                                                check=check)
            red = user
        except asyncio.TimeoutError:
            await redMessage.edit(content="Pas de joueur rouge ❌")
            return
        logger.info(f"{red} - Est le joueur red {interaction.guild.name}")
    elif mode == "pve":
        if not bot.user:
            await interaction.send("Erreur: le bot n'est pas prêt.")
            return
        red = bot.user
        redMessage = await interaction.send("Je serai l'adversaire rouge, tiens-toi prêt 😈")

    yellowPing = "<@!" + str(yellow.id) + "> 🟡"  # type: ignore[union-attr]
    redPing = "<@!" + str(red.id) + "> 🔴"  # type: ignore[union-attr]

    text = yellowPing + " et " + redPing + " tenez vous prêts !"
    gridMessage = await interaction.send(text)

    await asyncio.sleep(5)

    while not end:
        if tour == 1:
            text = "Tour n°" + str(tour) + " - " + yellowPing + "\n\n"
            text += "".join(numbers) + "\n"
            for row in grid:
                for case in row:
                    if case == 0:
                        text += "🔵"
                    elif case == 1:
                        text += "🔴"
                    elif case == 2:
                        text += "🟡"
                    else:
                        logger.info(f"ERROR - {case} - {row}")
                text += "\n"
            await gridMessage.edit(content=text)
            await gridMessage.add_reaction("1️⃣")
            await gridMessage.add_reaction("2️⃣")
            await gridMessage.add_reaction("3️⃣")
            await gridMessage.add_reaction("4️⃣")
            await gridMessage.add_reaction("5️⃣")
            await gridMessage.add_reaction("6️⃣")
            await gridMessage.add_reaction("7️⃣")
        elif tour % 2 == 0:
            await updateGrid(grid,
                             "Tour n°" + str(tour) + " - " + redPing + "\n",
                             gridMessage)
        else:
            await updateGrid(grid,
                             "Tour n°" + str(tour) + " - " + yellowPing + "\n",
                             gridMessage)

        if tour % 2 == 0:
            if mode == "pvp":
                def check(reaction, user):
                    return (user == red and str(reaction.emoji) in numbers
                            and reaction.message.id == gridMessage.id)
            elif mode == "pve":
                col = choose_ai_move(grid, difficulty=difficulty, playstyle=playstyle)
                await addChip(grid, col, tour)

        else:
            def check(reaction, user):
                return (user == yellow and str(reaction.emoji) in numbers
                        and reaction.message.id == gridMessage.id)

        try:
            if not (tour % 2 == 0 and mode == "pve"):
                reaction, user = await bot.wait_for("reaction_add",
                                                    timeout=120.0,
                                                    check=check)

                await gridMessage.remove_reaction(reaction, user)

                for i in range(len(numbers)):
                    if str(reaction.emoji) == numbers[i]:
                        await addChip(grid, i, tour)

            if tour > 6 and await checkWin(grid, tour):
                sent = False
                if tour % 2 == 0:
                    loser = yellow
                    winner = red
                    ping = redPing
                    if mode == "pve":
                        messages = [
                            "Hop-là, ca dégage la racaille",
                            "Robots 1 - 0 Humain",
                            "Pas de flag pour toi ce soir 🤠",
                            "Tu pensais vraiment pouvoir me battre ?",
                            "Trop facile",
                            "Ptdr tu l'avais pas vu genre ?",
                            "C'est pas avec ce niveau que tu arriveras à flagguer...",
                            "Try again. Noob.",
                            "Je me suis presque ennuyé tiens",
                            "Retourne aux challs Intro, ils sont plus de ton niveau"
                        ]
                        logger.info(
                            f"{loser} - A perdu contre le bot au P4 (noob)"
                        )
                        await changeScoreLeaderboard(loser.id, loser, win=False, filename="pve.txt")  # type: ignore[union-attr]
                        text = f"{ping} gagne ! (c'est moi)\n{random.choice(messages)}"
                else:
                    loser = red
                    winner = yellow
                    ping = yellowPing
                    if mode == "pve":
                        logger.info(
                            f"{winner} - A gagné contre le bot au P4 (gg)"
                        )
                        await changeScoreLeaderboard(winner.id, winner, win=True, filename="pve.txt")  # type: ignore[union-attr]
                        score = int((await getScoreLeaderBoard(winner.id, filename="pve.txt"))[0])  # type: ignore[union-attr]
                        if score == 3:
                            text = ping + " remporte ses 3 victoires d'affilé ! Voilà le flag : ||t'as vraiment cru que j'allais donner le flag en public ? Regarde tes DM petit filou, ou fais `/flag`||"
                            await interaction.send(text)
                            await send_mp(winner)
                            sent = True
                            # send MP
                            # flag, gg
                        elif score > 3:
                            text = f"Allez t'as gagné {ping}, t'es content avec tes {score} victoires d'affilé ? T'as déjà eu ton flag, va jouer ailleurs..."
                            # ouais bon on a compris
                        else:
                            text = f"{ping} remporte la victoire ! **Score actuel : {score} / 3** - Plus que {3 - score} avant le flag"
                            # play again
                logger.info(
                    f"{winner} - Est le gagnant vs {loser} ! {interaction.guild.name}"
                )
                if mode == "pvp":
                    await addScoreLeaderboard(winner.id, winner)  # type: ignore[union-attr]
                    await addLoseLeaderboard(loser.id, loser)  # type: ignore[union-attr]
                await gridMessage.add_reaction("✅")
                await updateGrid(
                    grid,
                    "Tour n°" + str(tour) + " - " + ping + "\n",
                    gridMessage,
                )
                if mode == "pvp":
                    score = (await getScoreLeaderBoard(winner.id))[0]  # type: ignore[union-attr]
                    place = await getPlaceLeaderbord(winner.id)  # type: ignore[union-attr]
                    text = f"{ping} gagne ! **Score actuel : {score} victoires** - {place}"
                if not sent:
                    await interaction.send(text)
                end = True

            elif tour >= 42:
                await gridMessage.add_reaction("✅")
                logger.info(
                    f"{red} et {yellow} - Sont à égalité ! {interaction.guild.name}"
                )
                if mode == "pvp":
                    await addScoreLeaderboard(yellow.id, yellow)  # type: ignore[union-attr]
                    await addScoreLeaderboard(red.id, red)  # type: ignore[union-attr]
                    text = (
                            "Bravo à vous deux, c'est une égalité ! Bien que rare, ça arrive... Donc une victoire en plus chacun ! gg\n"
                            "**Score de " + yellowPing + " : " +
                            (await getScoreLeaderBoard(yellow.id))[0] +  # type: ignore[union-attr]
                            " victoires !**\n **Score de " + redPing + " : " +
                            (await getScoreLeaderBoard(red.id))[0] + " victoires !**")  # type: ignore[union-attr]
                    await interaction.send(text)
                elif mode == "pve":
                    text = "Ah bah une égalité tiens, c'est rare... Viens on en discute en MP? Sinon fais `/flag`"
                    await changeScoreLeaderboard(yellow.id, yellow, win=False, filename="pve.txt", draw=True)  # type: ignore[union-attr]
                    await interaction.send(text)
                    await send_mp(yellow, type="draw")

                end = True

        except asyncio.TimeoutError:
            await gridMessage.add_reaction("❌")
            await gridMessage.add_reaction("⌛")
            if tour % 2 == 0:
                logger.info(
                    f"{yellow} - Est le gagnant ! {interaction.guild.name}"
                )
                await updateGrid(
                    grid, "Tour n°" + str(tour) + " - " + redPing + "\n",
                    gridMessage)
                await addScoreLeaderboard(yellow.id, yellow)  # type: ignore[union-attr]
                await addLoseLeaderboard(red.id, red)  # type: ignore[union-attr]
                # await score/place into variables and ensure place is a string fallback
                score = (await getScoreLeaderBoard(yellow.id))[0]  # type: ignore[union-attr]
                place = await getPlaceLeaderbord(yellow.id)  # type: ignore[union-attr]
                if place is None:
                    place = "Non classé"
                text = (
                    redPing + " n'a pas joué ! Alors **" + yellowPing +
                    " gagne !** (c'est le jeu ma pov lucette)\n Score actuel : "
                    + score + " victoires - " + place
                )
            else:
                logger.info(
                    f"{red} - Est le gagnant ! {interaction.guild.name}"
                )
                await updateGrid(
                    grid, "Tour n°" + str(tour) + " - " + redPing + "\n",
                    gridMessage)

                if mode == "pvp":
                    await addScoreLeaderboard(red.id, red)  # type: ignore[union-attr]
                    await addLoseLeaderboard(yellow.id, yellow)  # type: ignore[union-attr]
                    score = (await getScoreLeaderBoard(red.id))[0]  # type: ignore[union-attr]
                    place = await getPlaceLeaderbord(red.id)  # type: ignore[union-attr]
                    if place is None:
                        place = "Non classé"
                    text = (
                        yellowPing + " n'a pas joué ! Alors **" + redPing +
                        " gagne !** (fallait jouer, 2 min t'es large !)\n Score actuel : "
                        + score + " victoires - " + place
                    )
                elif mode == "pve":
                    await changeScoreLeaderboard(yellow.id, yellow, win=False, filename="pve.txt")  # type: ignore[union-attr]
                    text = f"J'en connais un qui est parti flag d'autres challs, et a abandonné le miens... Bah t'as perdu {yellowPing}, cheh"
            await interaction.send(text)
            end = True

        tour += 1


@commands.command()
async def p4(ctx):
    await puissance4(ctx)


async def updateLeaderboard(liste, filename="leaderboard.txt"):
    text = ""
    for line in liste:
        line = "-".join(line)
        if line[len(line) - 1] != "\n":
            line += "\n"
        text += line
    atomic_write_text("txt/" + filename, text)


async def getScoreLeaderBoard(id, filename="leaderboard.txt"):
    with open("txt/" + filename, "r+") as file:
        leaderboard_users = file.readlines()
    for i in range(len(leaderboard_users)):
        if str(id) in leaderboard_users[i]:
            parts = leaderboard_users[i].split("-")
            return parts[1].replace("\n", ""), parts[2].replace("\n", "")
    return "0", "0"


async def getPlaceLeaderbord(id):
    with open("txt/leaderboard.txt", "r+") as file:
        leaderboard_users = file.readlines()

    for i in range(len(leaderboard_users)):
        if str(id) in leaderboard_users[i]:
            i += 1
            if i == 1:
                return "1er/" + str(len(leaderboard_users))
            else:
                return str(i) + "e/" + str(len(leaderboard_users))
    return None


async def changeScoreLeaderboard(id, name, win=False, filename="leaderboard.txt", draw=False):
    with open("txt/" + filename, "r+") as file:
        leaderboard_users = [line.split("-") for line in file.readlines()]
    isIn = False
    for i in range(len(leaderboard_users)):
        if str(id) in leaderboard_users[i]:
            isIn = True
            leaderboard_users[i][1] = "0" if not win else str(int(leaderboard_users[i][1]) + 1)
            leaderboard_users[i][2] = leaderboard_users[i][2] if not draw else "1"
            if int(leaderboard_users[i][2]) == 0:
                leaderboard_users[i][3] = leaderboard_users[i][1]
            else:
                leaderboard_users[i][3] = str(
                    round(
                        float(leaderboard_users[i][1]) / float(leaderboard_users[i][2]),
                        2))
    if not isIn:
        line = (str(id) + "-1-0-1-" + str(name) + "\n").split("-")
        leaderboard_users.append(line)

    leaderboard_users.sort(reverse=True, key=lambda score: int(score[1]))
    await updateLeaderboard(leaderboard_users, filename=filename)


async def addScoreLeaderboard(id, name):
    with open("txt/leaderboard.txt", "r+") as file:
        leaderboard_users = [line.split("-") for line in file.readlines()]
    isIn = False
    for i in range(len(leaderboard_users)):
        if str(id) in leaderboard_users[i]:
            isIn = True
            leaderboard_users[i][1] = str(int(leaderboard_users[i][1]) + 1)
            if int(leaderboard_users[i][2]) == 0:
                leaderboard_users[i][3] = leaderboard_users[i][1]
            else:
                leaderboard_users[i][3] = str(
                    round(
                        float(leaderboard_users[i][1]) / float(leaderboard_users[i][2]),
                        2))
    if not isIn:
        line = (str(id) + "-1-0-1-" + str(name) + "\n").split("-")
        leaderboard_users.append(line)

    leaderboard_users.sort(reverse=True, key=lambda score: int(score[1]))
    await updateLeaderboard(leaderboard_users)


async def addLoseLeaderboard(id, name):
    with open("txt/leaderboard.txt", "r+") as file:
        leaderboard_users = [line.split("-") for line in file.readlines()]
    isIn = False
    for i in range(len(leaderboard_users)):
        if str(id) in leaderboard_users[i]:
            isIn = True
            leaderboard_users[i][2] = str(int(leaderboard_users[i][2]) + 1)
            if int(leaderboard_users[i][2]) == 0:
                leaderboard_users[i][3] = leaderboard_users[i][1]
            else:
                leaderboard_users[i][3] = str(
                    round(
                        float(leaderboard_users[i][1]) / float(leaderboard_users[i][2]),
                        2))
    if not isIn:
        line = (str(id) + "-0-1-0-" + str(name) + "\n").split("-")
        leaderboard_users.append(line)

    leaderboard_users.sort(reverse=True, key=lambda score: int(score[1]))
    await updateLeaderboard(leaderboard_users)


@app_commands.command(name="leaderboard", description="Affiche le classement au Puissance 4")
async def leaderboard(ctx: discord.Interaction):
    with open("txt/leaderboard.txt", "r+") as file:
        leaderboard_users = [line.split("-") for line in file.readlines()]

    numbers = [
        "1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"
    ]
    text = "Le classement du puissance 4 est composé de : \n\n"
    leaderSize = 5
    if len(leaderboard_users) <= leaderSize:
        if len(leaderboard_users) <= 0:
            text = "Bah ya personne... ***jouez !***"
        else:
            text += "Avec le plus de victoires : \n"
            for i in range(len(leaderboard_users)):
                name = leaderboard_users[i]
                text += (numbers[i] + " : **" + name[4].replace("\n", "") +
                         "** avec **" + name[1] + " victoires**\n")

            leaderboard_users.sort(reverse=True, key=lambda score: float(score[3]))
            text += "\nAvec le plus grand ratio Victoire/Défaite\n"
            for i in range(len(leaderboard_users)):
                name = leaderboard_users[i]
                text += (numbers[i] + " : **" + name[4].replace("\n", "") +
                         "** avec **" + name[3] + " V/D** (" + str(
                            round(
                                int(name[1]) /
                                (int(name[1]) + int(name[2])) * 100, 2)) +
                         "%)\n")
    else:
        text += "Avec le plus de victoires : \n"
        for i in range(leaderSize):
            name = leaderboard_users[i]
            text += (numbers[i] + " : **" + name[4].replace("\n", "") +
                     "** avec **" + name[1] + " victoires**\n")
        text += "*+" + str(len(leaderboard_users) -
                           leaderSize) + " autres joueurs*\n\n"

        leaderboard_users.sort(reverse=True, key=lambda score: float(score[3]))
        text += "Avec le plus grand ratio Victoire/Défaite\n"
        for i in range(leaderSize):
            name = leaderboard_users[i]
            text += (numbers[i] + " : **" + name[4].replace("\n", "") +
                     "** avec **" + name[3] + " V/D** (" + str(
                        round(
                            int(name[1]) /
                            (int(name[1]) + int(name[2])) * 100, 2)) + "%)\n")
        text += "*+" + str(len(leaderboard_users) - leaderSize) + " autres joueurs*"

    await ctx.response.send_message(text)


@app_commands.command(name="rank", description="Affiche le rang d'une personne au Puissance 4")
async def rank(ctx: discord.Interaction, user: typing.Optional[discord.Member]):
    with open("txt/leaderboard.txt", "r+") as file:
        leaderboard_users = [line.split("-") for line in file.readlines()]

    user_id = user.id if user is not None else ctx.user.id

    for i in range(len(leaderboard_users)):
        if str(user_id) in leaderboard_users[i]:
            await ctx.response.send_message(
                f"@{user_id} est **{str(i + 1)}e/{len(leaderboard_users)}** des victoires,"
                f" avec **{leaderboard_users[i][1]} victoires** !")
            break
    leaderboard_users.sort(reverse=True, key=lambda score: float(score[3]))

    for i in range(len(leaderboard_users)):
        name = leaderboard_users[i]
        if str(user_id) in name:
            await ctx.followup.send(
                f"@{user_id} est **{str(i + 1)}e/{len(leaderboard_users)}** des ratios,"
                f" avec **{name[3]} V/D**"
                f" ({str(round(int(name[1]) / (int(name[1]) + int(name[2])) * 100, 2))}%) !"
            )
            logger.info(round(33.3333333333333333, 2))
            return
    await ctx.response.send_message(
        "Mmmmh... Tu n'es pas dans le classement, essaies de jouer !")


async def setup(bot):
    for command in (puissance4, p4):
        bot.add_command(command)
    for command in (flag, leaderboard, rank):
        bot.tree.add_command(command)

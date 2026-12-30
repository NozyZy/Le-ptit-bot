# Tester le bot à la main (un seul compte suffit)

## 1. Mise en place (une seule fois)

1. Sur <https://discord.com/developers/applications> : **New Application**, puis onglet **Bot**.
   Ne réutilise pas le vrai bot : il répondrait en double.
2. Dans **Bot**, active les 3 **Privileged Gateway Intents** (Presence, Server Members, Message Content).
   Sans eux, le bot refuse de démarrer.
3. Si tu as déjà un `.env` avec un token qui marche, garde-le. Sinon : **Reset Token**, copie le token, et mets-le
   dans un fichier `.env` à la racine du projet (déjà ignoré par git) :

   ```ini
   DEVELOPMENT_TOKEN=ton_token
   ```

4. Invite ce bot sur ton serveur de test, en remplaçant `TON_ID` par l'**Application ID** (onglet General Information) :

   `https://discord.com/oauth2/authorize?client_id=TON_ID&scope=bot&permissions=309305011264`

   Si ce bot était déjà sur le serveur avec les droits administrateur, retire-les dans
   Paramètres du serveur > Rôles > rôle du bot. Sinon tu ne testes pas les nouvelles permissions.
5. Installe les dépendances (Python 3.12 ou plus) :

   ```bash
   python3 -m venv .venv
   ```

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

## 2. Lancer

```bash
.venv/bin/python bot.py --dev
```

Attends la ligne `------` et le nom de ton serveur juste au-dessus. Si les commandes slash n'apparaissent pas,
recharge Discord (Cmd+R). `Ctrl+C` arrête le bot.

## 3. À vérifier

Ton compte doit être administrateur du serveur. Garde le terminal visible : aucune ligne `ERROR` ni `Traceback`
ne doit apparaître. Certaines réactions sont aléatoires : réessaie plusieurs fois.

### Réactions (`cogs/reactions.py`)
- [X] `quoi`, `merci`, `tg` : le bot réagit (`quoi` : environ 3 fois sur 5)
- [X] `pokémon` : ton Pokémon du jour ; une 2e fois : le même, sans nouvelle capture
- [X] `--help`, puis `--dico` : l'aide, puis un nombre de mots

### Vie privée (`dico.py`)
- [X] Écris `zorglubinette` deux fois, puis `/search mot:zorglubinette` : le bot ne connaît **pas** ce mot
- [X] Ce mot n'apparaît ni dans le terminal, ni dans `data/dico.txt`
- [ ] `/collecte active:False` deux fois : confirmé, puis « déjà désactivé ». Pareil avec `active:True`
- [ ] En message privé au bot, `--calcul 3*4` répond 12, et `quoi` ne donne rien
- [ ] En message privé, `--help` donne la même aide que sur le serveur, et `--dico` et `--random` répondent

### Outils (`cogs/outils.py`)
- [ ] `--repeat salut` : ton message est supprimé et répété ; `--repeat` seul : un message d'aide
- [ ] `--randomWord 5` : 5 mots ; `--randomWord 100000000` : refus immédiat
- [ ] `--crypt bonjour`, `--calcul 5!`, `--randint 1,9`, `--poll question,a,b`, `/isprime nb:97`
- [ ] `/invite` : le lien se termine par `permissions=309305011264`

### Modération (`cogs/moderation.py`)
- [ ] `--clear 2` : supprime les 2 derniers messages et ta commande
- [ ] `/ban` puis `quoi` : plus de réaction ; `/unban` : elles reviennent
- [ ] `/mature` puis `/immature`
- [ ] `--rename Test`, puis `--resetname`

### Fun (`cogs/fun.py`)
- [ ] `/chat`, `/activity participants:1`, `/skin` : « réfléchit… » puis une réponse (ou un message d'erreur propre
      si le site est en panne)
- [ ] `--master a, b, c` et `--presentation a, b` : une image ou une explication
- [ ] `--game`, puis recopie le mot : tu as gagné

### Puissance 4 (`cogs/puissance4.py`)
- [ ] `--p4 pve facile`, clique sur 🟡 et joue une partie entière
- [ ] `/leaderboard` et `/rank`

### Jeu de l'amitié (`cogs/amitie.py`)
- [ ] `/amitie` : rejoins la partie. En mode `--dev`, le bot s'inscrit comme 2e joueur : lance, réponds, vote et
      va jusqu'aux résultats
- [ ] Recommence avec un autre mode

### Qui d'entre nous (`cogs/quidenous.py`)
- [ ] `/quidenous` : rejoins, puis démarre : « Il faut au moins 2 joueurs »
- [ ] `/addquidenous question:rien` : refus, il manque le point d'interrogation

### Pokémon et badges
- [ ] `/choose_starter`, puis `/pokedex`
- [ ] `/badges` : classés par catégorie ; `/badges obtenus:True` : du bronze au plus rare
- [ ] `/badge_leaderboard`, puis regarde `data/pokedex.json` : seul ton compte y figure
- [ ] `/combat` contre toi-même : refus

### Météo, rappels, anniversaire, profil
- [ ] `/meteo ville:Lyon`, puis `ville:Paris, Texas`, puis `ville:zzzzzz` : météo, météo du Texas, « Connais pas »
- [ ] `/rappel dans:1min texte:test` : ping après une minute. Recommence avec `prive:True`
- [ ] `/rappel dans:2min texte:reboot`, puis éteins et relance le bot : le rappel arrive quand même
- [ ] `/rappels` : la liste, puis annule-en un
- [ ] `/anniversaire definir` à la date du jour : message privé dans les 10 minutes (après 9 h)
- [ ] `/anniversaire voir`, puis `/anniversaire oublier`
- [ ] `/meteo ville:Valence` : celle de la Drôme, et l'Espagne dans les suggestions
- [ ] `/profil`, `/profil membre:` quelqu'un qui n'a jamais joué, puis le bot
- [ ] `/pokedex filtre:Doublons`, et `/echange` avec toi-même : refus

### Permissions
- [ ] Retire « Gérer les messages » au rôle du bot, puis `--clear 1` : il annonce la permission manquante.
      Remets-la ensuite.

## 4. Ce qu'un seul compte ne permet pas de tester

Il faut une 2e personne pour : une manche de `/quidenous`, le Puissance 4 à deux, `/combat` jusqu'au bout
(avec la météo affichée au début), `/echange`, l'anniversaire enregistré par quelqu'un d'autre,
le badge Jumeaux, et l'ajout d'un mot au dictionnaire (couvert par `tests/test_dico.py`).
Dix minutes avec un ami suffisent.

## 5. Nettoyer

Tes essais modifient des fichiers suivis par git (`txt/tg.txt`, `txt/bans.txt`, `txt/leaderboard.txt`...).
Regarde-les avec `git status`. S'il n'y a que tes essais dedans, annule-les :

```bash
git restore txt/
```

## 6. Mise en production

- **Avant** le premier lancement, vérifie que `txt/dico.txt` sur le serveur est bien la version à jour : elle est
  copiée une seule fois dans `data/dico.txt`, qui devient le vrai dictionnaire. Pense à sauvegarder `data/`.
- Sur chaque serveur Discord existant, un admin doit retirer « Administrateur » du rôle du bot et cocher les
  permissions listées dans `config.py`.

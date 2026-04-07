# bot.py
import os
import discord
import aiosqlite
import json
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
GUILD = os.getenv('DISCORD_GUILD')

intent = discord.Intents.default()
intent.message_content = True
intent.members = True

bot = commands.Bot(command_prefix='!teams:', intents=intent)

# client = discord.Client(intents=intent)

def parse_pokepaste(paste_text):
    team_data = []
    
    # 1. Define our baseline defaults
    default_evs = {"HP": 0, "Atk": 0, "Def": 0, "SpA": 0, "SpD": 0, "Spe": 0}
    default_ivs = {"HP": 31, "Atk": 31, "Def": 31, "SpA": 31, "SpD": 31, "Spe": 31}
    
    # Split the wall of text into individual Pokemon blocks using double-newlines
    pokemon_blocks = paste_text.replace('\r\n', '\n').strip().split('\n\n')
    
    for block in pokemon_blocks:
        lines = block.split('\n')
        if not lines or not lines[0]: 
            continue
            
        # The first line is always "Name @ Item" (or just "Name" if no item)
        first_line = lines[0]
        if '@' in first_line:
            name, item = first_line.split('@', 1) # Added the 1 just in case a nickname has an @!
        else:
            name = first_line
            item = "None"
            
        # Create a dictionary for this specific Pokemon
        pokemon = {
            "name": name.strip(),
            "item": item.strip(),
            "ability": "Unknown",
            # We must use .copy() so we don't accidentally overwrite our master templates!
            "evs": default_evs.copy(),
            "ivs": default_ivs.copy(),
            "moves": []
        }
        
        # Loop through the rest of the lines to grab the sub-details
        for line in lines[1:]:
            if line.startswith("Ability:"):
                pokemon["ability"] = line.replace("Ability:", "").strip()
                
            elif line.startswith("EVs:"):
                # Example: "EVs: 252 HP / 4 Def / 252 SpA"
                ev_string = line.replace("EVs:", "").strip()
                ev_parts = ev_string.split('/') # Splits into ["252 HP", " 4 Def", " 252 SpA"]
                for part in ev_parts:
                    val, stat = part.strip().split(' ') # Splits "252 HP" into "252" and "HP"
                    pokemon["evs"][stat] = int(val)
                    
            elif line.startswith("IVs:"):
                # Example: "IVs: 0 Atk / 30 Spe"
                iv_string = line.replace("IVs:", "").strip()
                iv_parts = iv_string.split('/')
                for part in iv_parts:
                    val, stat = part.strip().split(' ')
                    pokemon["ivs"][stat] = int(val)
                    
            elif line.startswith("-"):
                pokemon["moves"].append(line.replace("-", "").strip())
                
        team_data.append(pokemon)
        
    return team_data

@bot.command()
async def glorp(ctx):
    await ctx.send('Glorp!')

@bot.command()
async def ShowTeams(ctx, member: discord.Member = None):
    member = member or ctx.author

    async with aiosqlite.connect('teams_db.sqlite') as db:
        cursor = await db.execute('SELECT teams FROM users WHERE discord_id = ?', (member.id,))
        row = await cursor.fetchone()

        if (not row or row[0] == '{}'):
            await ctx.send(f'{member.name} has no teams saved yet!')
            return
        
        teams = json.loads(row[0])

        team_names = list(teams.keys())

        teams_list = "\n".join([f"- **{name}**" for name in team_names])
        await ctx.send(f"**{member.name}'s Saved Teams:**\n{teams_list}")

@bot.command()
async def ShowTeam(ctx, *, team_name: str, member: discord.Member = None):
    member = member or ctx.author

    async with aiosqlite.connect('teams_db.sqlite') as db:
        cursor = await db.execute('SELECT teams FROM users WHERE discord_id = ?', (member.id,))
        row = await cursor.fetchone()

        if (not row or row[0] == '{}'):
            await ctx.send(f'{member.name} has no teams saved yet!')
            return
        
        teams = json.loads(row[0])

        if (team_name not in teams):
            await ctx.send(f'{member.name} does not have a team named "{team_name}"!')
            return
        
        team_data = teams[team_name]

        embed = discord.Embed(
            title=f"{member.name}'s Team: {team_name}", 
            color=discord.Color.blue()
        )

        for pokemon in team_data:
            evs_list = [f"{v} {k}" for k, v in pokemon["evs"].items() if v > 0]
            evs_str = " / ".join(evs_list) if evs_list else "None"

            ivs_list = [f"{v} {k}" for k, v in pokemon["ivs"].items() if v < 31]
            ivs_str = f"**IVs:** {' / '.join(ivs_list)}\n" if ivs_list else ""
            
            moves_str = "\n".join([f"- {m}" for m in pokemon["moves"]])

            stats_str = (
                f"**Item:** {pokemon['item']}\n"
                f"**Ability:** {pokemon['ability']}\n"
                f"**EVs:** {evs_str}\n"
                f"{ivs_str}"
                f"**Moves:**\n{moves_str}"
            )

            embed.add_field(name=pokemon["name"], value=stats_str, inline=True)

        await ctx.send(embed=embed)

@bot.command()
async def RemoveTeam(ctx, *, team_name: str):
    user_id = ctx.author.id
    player_name = ctx.author.name

    async with aiosqlite.connect('teams_db.sqlite') as db:
        cursor = await db.execute('SELECT teams FROM users WHERE discord_id = ?', (user_id,))
        row = await cursor.fetchone()

        if (not row or row[0] == '{}'):
            await ctx.send(f'{player_name} has no teams saved yet!')
            return
        
        user_teams = json.loads(row[0])

        if (team_name not in user_teams):
            await ctx.send(f'{player_name} does not have a team named "{team_name}"!')
            return
        
        del user_teams[team_name]

        new_team_strings = json.dumps(user_teams)

        await db.execute('''
                         UPDATE users SET teams = ? where discord_id = ?
                         ''', (new_team_strings, user_id))
        await db.commit()

        await ctx.send(f'Team "{team_name}" has been removed for {player_name}!')

@bot.command()
async def MakeTeam(ctx, team_name: str, *, members: str):
    user_id = ctx.author.id
    player_name = ctx.author.name

    parsed_team = parse_pokepaste(members)

    async with aiosqlite.connect('teams_db.sqlite') as db:
        await db.execute('''
            INSERT OR IGNORE INTO users (discord_id, player_name) 
            VALUES (?, ?)
        ''', (user_id, player_name))

        await db.commit()

        cursor = await db.execute('SELECT teams FROM users WHERE discord_id = ?', (user_id,))
        row = await cursor.fetchone()

        user_teams = json.loads(row[0]) if row and row[0] else {}

        user_teams[team_name] = parsed_team

        new_team_strings = json.dumps(user_teams)

        await db.execute('''
                         UPDATE users SET teams = ? where discord_id = ?
                         ''', (new_team_strings, user_id))
        await db.commit()

        await ctx.send(f'Team "{team_name}" has been saved for {player_name}!')

@bot.event
async def on_ready():
    # print(f'{bot.user} has connected to Discord!')
    
    # Connect to a database file (this creates 'teams_db.sqlite' if it doesn't exist)
    async with aiosqlite.connect('teams_db.sqlite') as db:
        # Create a table for users if it doesn't exist yet
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                discord_id INTEGER PRIMARY KEY,
                player_name TEXT,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                teams TEXT DEFAULT '{}'
            )
        ''')
        # You would add more table creations here later (rosters, bans, etc.)
        await db.commit()
        
    print("Database is ready and connected!")

bot.run(TOKEN)
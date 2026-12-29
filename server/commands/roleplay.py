import random

import arrow
import time
import datetime
import pytimeparse
import shlex

from server import database
from server.constants import TargetType, BroadcastType
from server.exceptions import ClientError, ServerError, ArgumentError
from server.remote_client import RemoteClient
from server.scripting import evaluate_expression, resolve_value, ScriptingError, DivisionByZeroError

from . import mod_only, command, Arg

__all__ = [
    "ooc_cmd_roll",
    "ooc_cmd_rollp",
    "ooc_cmd_notecard",
    "ooc_cmd_notecard_clear",
    "ooc_cmd_notecard_reveal",
    "ooc_cmd_notecard_check",
    "ooc_cmd_vote",
    "ooc_cmd_vote_clear",
    "ooc_cmd_vote_reveal",
    "ooc_cmd_vote_check",
    "ooc_cmd_rolla_reload",
    "ooc_cmd_rolla_set",
    "ooc_cmd_rolla",
    "ooc_cmd_coinflip",
    "ooc_cmd_8ball",
    "ooc_cmd_rps",
    "ooc_cmd_rps_rules",
    "ooc_cmd_timer",
    "ooc_cmd_demo",
    "ooc_cmd_stop_demo",
    "ooc_cmd_trigger",
    "ooc_cmd_format_timer",
    "ooc_cmd_timer_interval",
    "ooc_cmd_ooc_actions",
    "ooc_cmd_sfx",
    "ooc_cmd_get_variable",
    "ooc_cmd_set_variable",
    "ooc_cmd_evaluate_variable",
]


def rtd(arg, default_vars={}):
    DICE_MAX = 11037
    NUMDICE_MAX = 20
    MODIFIER_LENGTH_MAX = 64
    MAXDIVZERO_ATTEMPTS = 10

    if arg == "":
        num_dice, chosen_max, modifiers = 1, 6, ""
    else:
        args = arg.split(" ")
        if len(args) == 2:
            dice_type, modifiers = args
        elif len(args) == 1:
            dice_type, modifiers = args[0], ""
        else:
            raise ArgumentError(
                "This command takes one or two arguments. "
                "Use /roll [<num of rolls>]d[<max>] [modifiers]"
            )
        if len(modifiers) > MODIFIER_LENGTH_MAX:
            raise ArgumentError(
                "The given modifier is too long to compute. Please try a shorter one"
            )

        dice_type = dice_type.split("d")
        if len(dice_type) == 1:
            dice_type.insert(0, 1)
        if dice_type[0] == "":
            dice_type[0] = "1"

        try:
            num_dice, chosen_max = int(dice_type[0]), int(dice_type[1])
        except ValueError:
            raise ArgumentError(
                "Expected integer value for number of rolls and max value of dice"
            )

        if not 1 <= num_dice <= NUMDICE_MAX:
            raise ArgumentError(
                "Number of rolls must be between 1 and {}".format(NUMDICE_MAX)
            )
        if not 1 <= chosen_max <= DICE_MAX:
            raise ArgumentError(
                "Dice value must be between 1 and {}".format(DICE_MAX)
            )

    special = "r" in modifiers  # 'r' is the roll variable

    parts = []
    total = 0

    for _ in range(num_dice):
        for _attempt in range(MAXDIVZERO_ATTEMPTS):
            raw_roll = random.randint(1, chosen_max)

            if modifiers == "":
                mid_roll = raw_roll
                display = str(raw_roll)
                break

            if special:
                # 'r' is a variable in the evaluator; the user writes the
                # whole formula themselves.
                expr = modifiers
                display = modifiers.replace("r", str(raw_roll)) + "="
            elif modifiers[0].isdigit():
                expr = f"{raw_roll}+{modifiers}"
                display = expr + "="
            else:
                expr = f"{raw_roll}{modifiers}"
                display = expr + "="

            variables = dict(default_vars)
            if special:
                variables["r"] = raw_roll

            try:
                mid_roll = round(evaluate_expression(expr, variables))
            except DivisionByZeroError:
                continue
            except ScriptingError as e:
                raise ArgumentError(
                    f"Given mathematical formula has a syntax error and cannot be computed: {e}"
                )
            break
        else:
            raise ArgumentError(
                "Given mathematical formula produces divisions by zero too often "
                "and cannot be computed"
            )

        total += mid_roll
        if modifiers != "":
            parts.append(f"{raw_roll}:{display}{mid_roll}")
        else:
            parts.append(str(mid_roll))

    roll = ", ".join(parts)
    if num_dice > 1:
        roll = "(" + roll + ")"

    return roll, num_dice, chosen_max, modifiers, total


@command(Arg("arg", rest=True, default="", help="[value/XdY] [modifier]"))
def ooc_cmd_roll(client, arg):
    """
    Roll a die. The result is shown publicly.
    Example: /roll 2d6 +5 would roll two 6-sided die and add 5 to every result.
    Rolls a 1d6 if blank
    X is the number of dice, Y is the maximum value on the die.
    Usage: /rollp [value/XdY] ["+5"/"-5"/"*5"/"/5"]
    """
    roll, num_dice, chosen_max, _modifiers, Sum = rtd(arg, client.area.variables)
    client.area.variables["roll_sum"] = Sum
    client.area.broadcast_ooc(
        f"[👉🎲] [{client.id}] {client.showname} rolled:\n {roll} out of {chosen_max}."
        + (f"\nThe total sum is {Sum}." if num_dice > 1 else "")
    )
    database.log_area("roll", client, client.area, message=f"{roll} out of {chosen_max}")


@command(Arg("arg", rest=True, default="", help="[value/XdY] [modifier]"))
def ooc_cmd_rollp(client, arg):
    """
    Roll a die privately. Same as /roll but the result is only shown to you and the CMs.
    Example: /roll 2d6 +5 would roll two 6-sided die and add 5 to every result.
    Rolls a 1d6 if blank
    X is the number of dice, Y is the maximum value on the die.
    Usage: /rollp [value/XdY] ["+5"/"-5"/"*5"/"/5"]
    """
    roll, num_dice, chosen_max, _modifiers, Sum = rtd(arg, client.area.variables)
    client.area.variables["hidden_roll_sum"] = Sum
    client.send_ooc(
        f"[Hidden] You rolled {roll} out of {chosen_max}." + (f"\nThe total sum is {Sum}." if num_dice > 1 else "")
    )
    for c in client.area.owners:
        c.send_ooc(f"[{client.area.id}]{client.showname} secretly rolled {roll} out of {chosen_max}.")
    client.area.send_owner_command(
        f"[👉🎲] [{client.id}] {client.showname} secretly rolled:\n {roll} out of {chosen_max}."
        + (f"\nThe total sum is {Sum}." if num_dice > 1 else "")
    )
    database.log_area("rollp", client, client.area, message=f"{roll} out of {chosen_max}")


@command(Arg("arg", rest=True, default="", help="message (blank shows yours)"))
def ooc_cmd_notecard(client, arg):
    """
    Write a notecard that can only be revealed by a CM.
    Usage: /notecard <message>
    """
    if len(arg) == 0:
        if client.id in client.area.cards:
            client.send_ooc(
                f"Your current notecard is {client.area.cards[client.char_name]}. Usage: /notecard <message>"
            )
        else:
            client.send_ooc("No notecard found. Usage: /notecard <message>")
        return
    client.area.cards[client.char_name] = (client.showname, arg)
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} wrote a note card.")
    database.log_area("notecard", client, client.area)


@mod_only(area_owners=True)
@command()
def ooc_cmd_notecard_clear(client):
    """
    Clear all notecards as a CM.
    Usage: /notecard_clear
    """
    client.area.cards.clear()
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} has cleared all the note cards in this area.")
    database.log_area("notecard_clear", client, client.area)


@mod_only(area_owners=True)
@command(Arg("autoclear", bool, default=True, help="off/0/false keeps the cards"))
def ooc_cmd_notecard_reveal(client, autoclear):
    """
    Reveal all notecards and their owners.
    Set [clear] to 0 if you don't want the notecards to automatically clear after revealing.
    Usage: /notecard_reveal [clear]
    """
    if len(client.area.cards) == 0:
        raise ClientError("There are no cards to reveal in this area.")
    msg = "Note cards have been revealed:"
    for card_charname, card_data in client.area.cards.items():
        card_showname = card_data[0]
        card_msg = card_data[1]
        card_owner_display = f"[DC] {card_showname}"
        card_owner = client.server.client_manager.get_targets(client, TargetType.CHAR_NAME, card_charname, False)
        if len(card_owner) > 0:
            card_owner = card_owner[0]
            card_owner_display = f"[{card_owner.id}] {card_owner.showname}"
        msg += f"\n{card_owner_display}: {card_msg}"

    # Reveal the notecards in OOC!
    client.area.broadcast_ooc(msg)

    # Check if notecards auto-clear or not
    if autoclear:
        client.area.cards.clear()
        client.area.broadcast_ooc(f"Notecards have been cleared.")
    else:
        client.send_ooc("Use /notecard_clear for clearing.")

    database.log_area("notecard_reveal", client, client.area)


@mod_only(area_owners=True)
@command()
def ooc_cmd_notecard_check(client):
    """
    Check all notecards and their owners privately with a message telling others you've done so.
    Usage: /notecard_check
    """
    if len(client.area.cards) == 0:
        raise ClientError("There are no notecards to check in this area.")
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} has checked the notecards in this area.")
    msg = "Notecards in this area:"
    for card_charname, card_data in client.area.cards.items():
        card_showname = card_data[0]
        card_msg = card_data[1]
        card_owner_display = f"[DC] {card_showname}"
        card_owner = client.server.client_manager.get_targets(client, TargetType.CHAR_NAME, card_charname, False)
        if len(card_owner) > 0:
            card_owner = card_owner[0]
            card_owner_display = f"[{card_owner.id}] {card_owner.showname}"
        msg += f"\n{card_owner_display}: {card_msg}"

    client.send_ooc(msg)
    client.send_ooc("Use /notecard_clear for clearing, or /notecard_reveal to reveal the results publicly.")
    database.log_area("notecard_check", client, client.area)


@command(Arg("id", int, help="target client ID"))
def ooc_cmd_vote(client, id):
    """
    Cast a vote for a particular user that can only be revealed by a CM.
    Usage: /vote <id>
    """
    if client.char_name in [y for x in client.area.votes.values() for y in x]:
        raise ArgumentError("You already cast your vote! Wait on the CM to /vote_clear.")
    targets = client.server.client_manager.get_targets(client, TargetType.ID, id, False)
    if not targets:
        raise ArgumentError("Target not found.")
    target = targets[0]
    client.area.votes.setdefault(target.char_name, []).append(client.char_name)
    if client.area.public_votes:
        client.area.broadcast_ooc(f"[{client.id}] {client.showname} cast a vote for [{target.id}] {target.showname}.")
    else:
        client.area.broadcast_ooc(f"[{client.id}] {client.showname} cast a vote.")
    database.log_area("vote", client, client.area)


@mod_only(area_owners=True)
@command(Arg("arg", rest=True, default="", help="voter char folder (blank clears all)"))
def ooc_cmd_vote_clear(client, arg):
    """
    Clear all votes as a CM.
    Include [char_folder] (case-sensitive) to only clear a specific voter.
    Usage: /vote_clear [char_folder]
    """
    if arg != "":
        for value in client.area.votes.values():
            if arg in value:
                value.remove(arg)
                client.area.broadcast_ooc(f"[{client.id}] {client.showname} has cleared {arg}'s vote.")
                return
        raise ClientError(
            f"No vote was cast by {arg}! (This is case-sensitive - are you sure you spelled the voter character folder right?)"
        )
    client.area.votes.clear()
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} has cleared all the votes in this area.")
    database.log_area("vote_clear", client, client.area)


def get_vote_results(client, votes):
    def get_showname(target_name):
        """Helper function to convert a charname to showname format."""
        owners = client.server.client_manager.get_targets(client, TargetType.CHAR_NAME, target_name, False)
        if owners:
            owner = owners[0]
            return f"[{owner.id}] {owner.showname}"
        return target_name

    # Sort votes by count (ascending)
    sorted_votes = sorted(votes.items(), key=lambda x: len(x[1]))

    msg_lines = []
    max_votes = 0

    for candidate, voters in sorted_votes:
        # Process voters
        voter_names = [get_showname(voter) for voter in voters]
        voters_str = ", ".join(voter_names)

        # Process candidate
        candidate_name = get_showname(candidate)

        # Build vote line
        vote_count = len(voters)
        plural = "s" if vote_count > 1 else ""
        msg_lines.append(f"🗳️{vote_count} vote{plural} for {candidate_name}\n   ◽ Voted by {voters_str}.")

        # Track max votes
        if vote_count > max_votes:
            max_votes = vote_count

    # Find winners
    winners = [get_showname(k) for k, v in sorted_votes if len(v) == max_votes]

    # Add winner/tie message
    if len(winners) > 1:
        msg_lines.append(f"{', '.join(winners)} have tied for most votes.")
    else:
        msg_lines.append(f"{winners[0]} has most votes.")

    return "\n".join(msg_lines)


@mod_only(area_owners=True)
@command(Arg("autoclear", bool, default=True, help="off/0/false keeps the votes"))
def ooc_cmd_vote_reveal(client, autoclear):
    """
    Reveal the number of votes, the voters and those with the highest amount of votes.
    Usage: /vote_reveal
    """
    if len(client.area.votes) == 0:
        raise ClientError("There are no votes to reveal in this area.")
    msg = "Votes have been revealed:"
    msg += get_vote_results(client, client.area.votes)
    client.area.broadcast_ooc(msg)

    # Check if votes auto-clear or not
    if autoclear:
        client.area.votes.clear()
        client.area.broadcast_ooc(f"Votes have been cleared.")
    else:
        client.send_ooc("Use /vote_clear for clearing.")

    database.log_area("vote_reveal", client, client.area)


@mod_only(area_owners=True)
@command()
def ooc_cmd_vote_check(client):
    """
    Check the number of votes, the voters and those with the highest amount of votes privately with a message telling others you've done so.
    Usage: /vote_check
    """
    if len(client.area.votes) == 0:
        raise ClientError("There are no votes to check in this area.")
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} has checked the votes in this area.")
    msg = "Votes in this area:\n"
    msg += get_vote_results(client, client.area.votes)
    client.send_ooc(msg)
    client.send_ooc("Use /vote_clear for clearing, or /vote_reveal to reveal the results publicly.")
    database.log_area("vote_check", client, client.area)


@mod_only()
@command()
def ooc_cmd_rolla_reload(client):
    """
    Reload ability dice sets from a configuration file.
    Usage: /rolla_reload
    """
    rolla_reload(client.area)
    client.send_ooc("Reloaded ability dice configuration.")
    database.log_area("rolla_reload", client, client.area)


def rolla_reload(area):
    try:
        import yaml

        with open("config/dice.yaml", "r", encoding="utf-8") as dice:
            area.ability_dice = yaml.safe_load(dice)
    except Exception:
        raise ServerError("There was an error parsing the ability dice configuration. Check your syntax.")


@command(Arg("arg", rest=True, default="", help="ability set name"))
def ooc_cmd_rolla_set(client, arg):
    """
    Choose the set of ability dice to roll.
    Usage: /rolla_set <name>
    """
    if not hasattr(client.area, "ability_dice"):
        rolla_reload(client.area)
    available_sets = ", ".join(client.area.ability_dice.keys())
    if len(arg) == 0:
        raise ArgumentError(f"You must specify the ability set name.\nAvailable sets: {available_sets}")
    elif arg not in client.area.ability_dice:
        raise ArgumentError(f"Invalid ability set '{arg}'.\nAvailable sets: {available_sets}")
    client.ability_dice_set = arg
    client.send_ooc(f"Set ability set to {arg}.")


def rolla(ability_dice):
    max_roll = ability_dice["max"] if "max" in ability_dice else 6
    roll = random.randint(1, max_roll)
    ability = ability_dice[roll] if roll in ability_dice else "Nothing happens."
    return (roll, max_roll, ability)


@command()
def ooc_cmd_rolla(client):
    """
    Roll a specially labeled set of dice (ability dice).
    Usage: /rolla
    """
    if not hasattr(client.area, "ability_dice"):
        rolla_reload(client.area)
    if not hasattr(client, "ability_dice_set"):
        raise ClientError("You must set your ability set using /rolla_set <name>.")
    ability_dice = client.area.ability_dice[client.ability_dice_set]
    roll, max_roll, ability = rolla(ability_dice)
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} rolled a {roll} (out of {max_roll}): {ability}.")
    database.log_area("rolla", client, client.area, message=f"{roll} out of {max_roll}: {ability}")


@command()
def ooc_cmd_coinflip(client):
    """
    Flip a coin. The result is shown publicly.
    Usage: /coinflip
    """
    coin = ["heads", "tails"]
    flip = random.choice(coin)
    client.area.broadcast_ooc(f"[{client.id}] {client.showname} flipped a coin and got {flip}.")
    database.log_area("coinflip", client, client.area, message=flip)


@command(Arg("arg", rest=True, help="your question"))
def ooc_cmd_8ball(client, arg):
    """
    Answers a question. The result is shown publicly.
    Usage: /8ball <question>
    """

    if len(arg) == 0:
        raise ArgumentError("You need to ask a question")
    if len(arg) > 128:
        raise ArgumentError("Your question is too long!")
    rolla_reload(client.area)
    ability_dice = client.area.ability_dice["8ball"]
    client.area.broadcast_ooc(
        f'{client.showname} asked the 8ball - "{arg}", and it responded: "{rolla(ability_dice)[2]}".'
    )


@command(Arg("arg", rest=True, default="", help="your choice (blank shows rules)"))
def ooc_cmd_rps(client, arg):
    """
    Starts a match of Rock Paper Scissors.
    If [choice] is not provided, view current RPS rules.
    Usage: /rps [choice]
    To abandon the match, use /rps cancel
    """
    # format:
    # [
    #   [a, b, c, ...] where 'a' beats 'b', 'c', ...
    # ]

    rps_rules = client.area.area_manager.rps_rules

    # Strip the input of blank spaces on edges
    arg = arg.strip()

    # If doing /rps by itself, simply tell the user the rules.
    if not arg:
        msg = "RPS rules:"
        for i, rule in enumerate(rps_rules):
            msg += f"\n  {i+1}) "
            choice = rule[0]
            msg += choice
            if len(choice) > 1:
                losers = ", ".join(rule[1:])
                msg += f" beats {losers}"
        client.send_ooc(msg)
        return

    if arg.lower() in ["clear", "cancel"]:
        if client.rps_choice:
            client.area.broadcast_ooc(
                f"[{client.id}] {client.showname} no longer wants to play 🎲Rock Paper Scissors🎲... 🙁"
            )
        client.rps_choice = ""
        client.send_ooc("You cleared your choice.")
        return

    # List of our available choices
    choices = []
    for rule in rps_rules:
        rule = rule[0].lower()
        if rule not in choices:
            choices.append(rule)
    picked = ""
    for choice in choices:
        # Exact match, can't get better than this. Break out of the loop
        if arg.lower() == choice:
            picked = choice
            break
        # Fuzzy match, queue up our pick but look if we can get something better
        if arg.lower() in choice:
            picked = choice

    if picked not in choices:
        raise ArgumentError(f"Invalid choice! Available choices are: {', '.join(choices)}")

    # If we already have made a rps choice before, simply silently swap our choice.
    if client.rps_choice:
        client.rps_choice = picked
        client.send_ooc(f"Swapped your choice to {client.rps_choice}!")
        return

    # Set our Rock Paper Scissors choice
    client.rps_choice = picked

    # Loop through clients in area to see if they're waiting on the challenge
    # TODO: this method is gonna be bug-prone, please fix.
    target = None
    for c in client.area.clients:
        if c == client:
            continue
        if c.rps_choice:
            target = c
            break

    # Look for our opponent if none is present
    if not target:
        msg = f"[{client.id}] {client.showname} wants to play 🎲Rock Paper Scissors🎲!\n❕ Do /rps [choice] to challenge them! ❕"
        client.area.broadcast_ooc(msg)
        client.send_ooc(f"You picked {client.rps_choice}!")
        return

    # Start constructing our output message
    msg = "🎲Rock Paper Scissors🎲"
    msg += f"\n  ◽ [{target.id}] {target.showname} picks {target.rps_choice}!"
    msg += f"\n  ◽ [{client.id}] {client.showname} picks {client.rps_choice}!"

    # Calculate our winner
    a = target.rps_choice.lower()
    b = client.rps_choice.lower()
    winner = None
    for rule in rps_rules:
        rule = [r.lower() for r in rule]
        choice = rule[0]
        losers = []
        if len(rule) > 1:
            losers = rule[1:]
        if a in choice and b in losers:
            winner = target
            break
        elif b in choice and a in losers:
            winner = client
            break

    # Congratulate our winner or announce a tie
    if winner:
        msg += f"\n  🏆[{winner.id}] {winner.showname} WINS!!!🏆"
    else:
        msg += f"\n  👔It's a tie!👔"

    # Announce the message!
    client.area.broadcast_ooc(msg)

    # Clear the game for our 2 contestants
    target.rps_choice = ""
    client.rps_choice = ""


@mod_only(area_owners=True)
@command(Arg("arg", rest=True, default="", help="action + rule, e.g. add rock beats scissors"))
def ooc_cmd_rps_rules(client, arg):
    """
    Review or change rps rules
    Usage:  /rps_rules - review current rules, indexed
            /rps_rules <add|new|+> [a beats b, c, d, ...] - add a new rule, or rules if the param is split by line break
            /rps_rules <del|remove|-> [index] - delete a rule at index
            /rps_rules <clear|clean|reset|wipe> - wipe all current rules
    """
    # client.area.area_manager.rps_rules

    # Strip the input of blank spaces on edges
    arg = arg.strip()

    # If doing /rps_rules by itself, simply tell the user the rules.
    if not arg:
        ooc_cmd_rps(client, "")
        return

    try:
        args = arg.split(maxsplit=1)
        action = args[0]
        param = ""
        if len(args) > 1:
            param = args[1]
        if action.lower() in ["add", "new", "+"]:
            rules = param.splitlines()
            for rule in rules:
                newrule = rule.split("beats")
                newrule = [newrule[0].strip()] + newrule[1].strip().split(",")
                newrule = [a.strip() for a in newrule]
                client.area.area_manager.rps_rules.append(newrule)
                client.send_ooc(f"Added a new rule: {rule}")
        elif action.lower() in ["del", "remove", "-"]:
            index = int(param) - 1
            if index < 0 or index >= len(client.area.area_manager.rps_rules):
                raise ArgumentError("Invalid index!")
            client.send_ooc(f"Deleted a rule: {client.area.area_manager.rps_rules[index]}")
            client.area.area_manager.rps_rules.pop(index)
        elif action.lower() in ["clear", "clean", "reset", "wipe"]:
            client.send_ooc("Deleted all rules.")
            client.area.area_manager.rps_rules.clear()
        else:
            raise ArgumentError("Invalid action!")
    except ValueError:
        raise ArgumentError("Invalid parameter!")


def _timer_state_text(timer):
    if timer.started:
        remaining = timer.target - arrow.get()
    else:
        remaining = timer.static
    return str(remaining)


def _timer_list_line(timer, timer_id):
    line = f"Timer {timer_id}"
    if timer.character is not None:
        line += f" [{timer.character}]"
    if timer.hidden:
        line += " (hidden)"
    return line + f" is at {_timer_state_text(timer)}"


def _resolve_timer_target(hub, token):
    """Resolve a target token to a canonical hub character folder."""
    folders = list(getattr(hub, "char_list", ()))
    matching_folder = None
    lowered = token.lower()
    for folder in folders:
        if folder.lower() == lowered:
            matching_folder = folder
            break

    if token.isdigit():
        matching_clients = [
            c
            for area in getattr(hub, "areas", ())
            for c in list(getattr(area, "clients", ()))
            if not getattr(c, "is_automation", False) and str(c.id) == token
        ]
        if matching_clients:
            target_client = matching_clients[0]
            char_id = getattr(target_client, "char_id", None)
            if char_id is None or char_id < 0 or char_id >= len(folders):
                raise ArgumentError(
                    f"Client {token} has no character selected - cannot attach a timer."
                )
            return folders[char_id]

    if matching_folder is not None:
        return matching_folder

    for folder in folders:
        if folder.lower().startswith(lowered + " "):
            raise ArgumentError(
                f"Target '{token}' not found. Character folders with spaces must "
                f'be quoted, e.g. /timer <id> "{folder}" <time> <action>.'
            )
    raise ArgumentError(
        f"Unknown timer target '{token}'. Use an online client ID or a valid character folder."
    )


def _timer_target_visible(client, hub, timer, folder):
    from server.timer import is_cm_plus

    if is_cm_plus(client):
        return True
    if timer.hidden:
        return False
    char_id = getattr(client, "char_id", None)
    char_list = getattr(hub, "char_list", ())
    if char_id is None or char_id < 0 or char_id >= len(char_list):
        return False
    return char_list[char_id].lower() == folder.lower()


@command(Arg("arg", rest=True, default="", help="<id> [target] [time/start/pause/unset/cmd]"))
def ooc_cmd_timer(client, arg):
    """
    Manage a countdown timer in the current area. Note that timer of ID `0` is hub-wide. All other timer ID's are local to area.
    Anyone can check ongoing timers, their status and time left using `/timer <id>`, so `/timer 0`.
    `[time]` can be formated as `10m5s`, or `"10 minutes 5 seconds"` (quotes included) - full list of time formats: https://pypi.org/project/pytimeparse/
    You can optionally add or subtract time, like so: `/timer 0 +5s` to add `5` seconds to timer id `0`.
    `start` starts the previously set timer, so `/timer 0 start`.
    `pause` OR `stop` pauses the timer that's currently running, so `/timer 0 pause`.
    `unset` OR `clear` removes the timer so it no longer shows up.
    `hide` hides the timer from non-CM+ clients (only CM+ can see it). Use `unset` to remove it.
    Target a client by ID or a character folder to attach the timer to that character:
    `/timer 5 12 10m start` or `/timer 5 "Phoenix Wright" 10m start`. Quote folders containing spaces.
    Character timers override public timers with the same ID for that character and follow the character across clients/areas in the hub.
    Commands can also be passed - /cmd is a command that you want to run when the timer expires. That command will be added to the stack of commands to run.
    For example, `/timer 0 /h hello there` will say "hello there" in hub chat as your client. Adding `/timer 0 /timer 0 hide` will also hide the timer when it expires.
    If you want to clear all commands, use `/timer <id> /clear`
    Usage:
    /timer <id> [target] [time] [start|pause/stop|unset|hide]
    /timer <id> [target] /cmd
    """

    args = shlex.split(arg)
    if len(args) < 1:
        msg = "Currently active timers:"
        hub = client.area.area_manager
        from server.timer import is_cm_plus

        if is_cm_plus(client):
            timer = hub.timer
            if timer.set:
                msg += "\n" + _timer_list_line(timer, 0)
            for timer_id, timer in enumerate(client.area.timers):
                if timer.set:
                    msg += "\n" + _timer_list_line(timer, timer_id + 1)
            registry = getattr(hub, "character_timers", None)
            if registry is not None:
                for timer in registry.iter_set_timers():
                    msg += "\n" + _timer_list_line(timer, timer.id)
        else:
            for timer_id in range(21):
                timer, visible = client.area.resolve_timer_for_client(client, timer_id)
                if visible and timer.set:
                    msg += "\n" + _timer_list_line(timer, timer_id)
        client.send_ooc(msg)
        return

    # TI packet specification:
    # TI#TimerID#Type#Value#%
    # TimerID = from 0 to 4 (5 possible timers total)
    # Type 0 = start/resume/sync timer at time
    # Type 1 = pause timer at time
    # Type 2 = show timer
    # Type 3 = hide timer
    # Value = Time to set on the timer
    try:
        timer_id = int(args[0])
    except ValueError:
        raise ArgumentError("Invalid ID. Usage: /timer <id>")
    if timer_id < 0 or timer_id > 20:
        raise ArgumentError("Invalid ID. Usage: /timer <id>")

    hub = client.area.area_manager
    target_folder = None
    rest = []
    if len(args) > 1:
        candidate = args[1]
        action_words = {
            "start", "pause", "stop", "unset", "clear", "hide",
        }
        is_public_syntax = (
            candidate.startswith("/")
            or candidate.lower() in action_words
            or pytimeparse.parse(candidate) is not None
        )
        if is_public_syntax:
            rest = args[1:]
        else:
            target_folder = _resolve_timer_target(hub, candidate)
            rest = args[2:]

    registry = getattr(hub, "character_timers", None)

    if not rest:
        if target_folder is not None:
            timer = registry.get(target_folder, timer_id) if registry is not None else None
            if (
                timer is not None
                and timer.set
                and _timer_target_visible(client, hub, timer, target_folder)
            ):
                client.send_ooc(_timer_list_line(timer, timer_id))
            else:
                client.send_ooc(f"Timer {timer_id} is unset.")
            return
        if target_folder is None:
            timer, visible = client.area.resolve_timer_for_client(client, timer_id)
            if visible and timer.set:
                client.send_ooc(_timer_list_line(timer, timer_id))
            else:
                client.send_ooc(f"Timer {timer_id} is unset.")
            return

    if not (client in client.area.owners) and not client.is_mod:
        raise ArgumentError("Only CMs or GMs can modify timers. Usage: /timer <id>")
    if timer_id == 0 and not (client in hub.owners) and not client.is_mod:
        raise ArgumentError("Only GMs can set hub-wide timer ID 0. Usage: /timer <id>")

    if target_folder is not None:
        if registry is None:
            raise ArgumentError("Character timers are not available in this hub.")
        timer = registry.get_or_create(target_folder, timer_id)
    elif timer_id == 0:
        timer = hub.timer
    else:
        timer = client.area.timers[timer_id - 1]

    command_arg = rest[0]
    duration_arg = rest[0]
    duration = pytimeparse.parse(duration_arg)
    if duration is not None:
        if timer.set:
            if timer.started:
                if not (duration_arg[0] == "+" or duration < 0):
                    timer.target = arrow.get()
                timer.target = timer.target.shift(seconds=duration)
                timer.static = timer.target - arrow.get()
            else:
                if not (duration_arg[0] == "+" or duration < 0):
                    timer.static = datetime.timedelta(0)
                timer.static += datetime.timedelta(seconds=duration)
        else:
            timer.static = datetime.timedelta(seconds=abs(duration))
            timer.set = True
        if len(rest) > 1:
            command_arg = rest[1]

    def sync_timer():
        if target_folder is not None:
            registry.notify_timer_changed(timer)
        elif timer_id == 0:
            hub.sync_timer(timer_id)
        else:
            client.area.sync_timer(timer_id)

    def set_hidden(hidden):
        timer.hidden = hidden
        state = "hidden from non-CM+ clients" if hidden else "visible"
        client.send_ooc(f"Timer {timer_id} is now {state}.")
        sync_timer()

    if duration is None and command_arg.lower() == "hide":
        set_hidden(True)
        return

    if not timer.set:
        client.send_ooc(f"Timer {timer_id} is not set in this area.")
        return

    if command_arg == "start" and not timer.started:
        timer.target = timer.static + arrow.get()
        timer.started = True
        client.send_ooc(f"Starting timer {timer_id}.")
    elif command_arg in ("pause", "stop") and timer.started:
        timer.static = timer.target - arrow.get()
        timer.started = False
        client.send_ooc(f"Stopping timer {timer_id}.")
    elif command_arg in ("unset", "clear"):
        timer.set = False
        timer.started = False
        timer.hidden = False
        timer.static = None
        timer.target = None
        timer.commands.clear()
        if timer.schedule:
            timer.schedule.cancel()
            timer.schedule = None
        client.send_ooc(f"Timer {timer_id} unset and cleared.")
        sync_timer()
        return
    elif rest[0].startswith("/"):
        full = " ".join(rest)[1:]
        if full == "":
            txt = f"Timer {timer_id} commands:"
            for command in timer.commands:
                txt += f"  \n/{command}"
            txt += "\nThey will be called once the timer expires."
            client.send_ooc(txt)
            return
        if full.lower() == "clear":
            timer.commands.clear()
            client.send_ooc(f"Clearing all commands for Timer {timer_id}.")
            return

        cmd = full.split(" ")[0]
        from server.commands import resolve_command

        if resolve_command(client.server, cmd) is None:
            client.send_ooc(f"[Timer {timer_id}] Invalid command: {cmd}. Use /help to find up-to-date commands.")
            return
        # Commands capture the area active when the first command is added;
        # later timer edits from elsewhere must not retarget existing commands.
        if target_folder is None or not timer.commands:
            timer.area = client.area
        if timer_id == 0 and target_folder is None:
            timer.hub = hub
        timer.commands.append(full)
        client.send_ooc(f"Adding command to Timer {timer_id}: /{full}")
        return

    if command_arg.lower() == "hide":
        timer.hidden = True

    # Record the area/hub scope public timers belong to. Character timers
    # capture the area when a command is attached instead.
    if target_folder is None:
        timer.area = client.area
        if timer_id == 0:
            timer.hub = hub

    sync_timer()
    client.send_ooc(f"Timer {timer_id} is at {timer.static}")

    from server.timer import start_schedule

    start_schedule(timer)


@mod_only(area_owners=True)
@command(Arg("arg", rest=True, default="", help="evidence name/id (blank stops)"))
def ooc_cmd_demo(client, arg):
    """
    Usage:
    /demo <evidence_id> or /demo <evidence_name>
    Use /demo to stop demo
    """
    if arg == "":
        client.area.stop_demo()
        client.send_ooc("Stopping demo playback...")
        return
    rate_limit_ms = client.server.config.get("demo_rate_limit_ms", 1000)
    if rate_limit_ms > 0 and (time.time() * 1000 - client.last_demo_call) < rate_limit_ms:
        client.send_ooc("Please wait a bit before calling /demo again!")
        return
    evidence = None
    if arg.isnumeric():
        arg = str(int(arg) - 1)
    for i, evi in enumerate(client.area.evi_list.evidences):
        if arg.lower() == evi.name.lower() or arg == str(i):
            evidence = evi
            break
    if not evidence:
        raise ArgumentError("Target evidence not found!")

    client.last_demo_call = time.time() * 1000
    for c in client.area.clients:
        if c in client.area.owners:
            c.send_ooc(f"Starting demo playback using evidence '{evidence.name}'...")

    client.area.play_demo(client, evidence)


@mod_only(hub_owners=True)
@command(Arg("arg", rest=True, default="", help="all (or blank for this area)"))
def ooc_cmd_stop_demo(client, arg):
    """
    Stop demo playback. Stops the demo in the current area, or all demos in
    the hub when given 'all'.
    Usage: /stop_demo [all]
    """
    if arg.strip().lower() == "all":
        hub = client.area.area_manager
        stopped = 0
        for area in hub.areas:
            if area.demo_runner is not None and area.demo_runner.running:
                area.stop_demo()
                stopped += 1
        hub.broadcast_ooc(
            f"{client.showname} stopped {stopped} demo playback "
            f"{'scripts' if stopped != 1 else 'script'} in this hub."
        )
        return
    area = client.area
    if area.demo_runner is None or not area.demo_runner.running:
        raise ArgumentError("No demo is currently playing in this area.")
    area.stop_demo()
    area.broadcast_ooc(f"{client.showname} stopped the demo playback in this area.")


@mod_only(area_owners=True)
@command(Arg("arg", rest=True, default="", help="trig cmd arg(s)"))
def ooc_cmd_trigger(client, arg):
    """
    Set up a trigger for this area which, when fulfilled, will call the command.
    `trig` is the trigger keyword. Available keywords are 'join', 'leave' and 'present id' where id is the evidence ID.
    `cmd` is the standard command name, such as 'lock' to call the `lock` command when trigger is fulfilled.
    `arg(s)` are the arguments of the command, so in `bg default`, `default` is the argument
    CM's, GM's and Mods are ignored by triggers.
    Usage:
    /trigger trig cmd arg(s)
    """
    if arg == "":
        msg = "This area's triggers are:"
        for key, value in client.area.triggers.items():
            msg += f'\nCall "{value}" on {key}'
        msg = "\nEvidence triggers:"
        for evidence in client.area.evi_list.evidences:
            if "present" in evidence.triggers:
                value = evidence.triggers["present"]
                if value != "":
                    msg += f'\n💼{evidence.name}: Call "{value}" on present'
        client.send_ooc(msg)
        return
    if arg.lower().startswith("present "):
        args = arg.split(" ", 2)
        trig = args[0].lower()
        if len(args) <= 1:
            raise ArgumentError("Please provide target evidence!")
        _id = args[1]
        evidence = None
        if _id.isnumeric():
            _id = str(int(_id) - 1)
        for i, evi in enumerate(client.area.evi_list.evidences):
            if _id.lower() == evi.name.lower() or _id == str(i):
                evidence = evi
                break
        if not evidence:
            raise ArgumentError("Target evidence not found!")
        if len(args) <= 2:
            client.send_ooc(f'Call "{evidence.triggers[trig]}" on trigger "{trig}"')
            return
        val = args[2]
        evidence.triggers[trig] = val
        client.send_ooc(f'Changed to Call "{val}" on trigger "{trig}"')
    else:
        args = arg.split(" ", 1)
        trig = args[0].lower()
        if trig not in client.area.triggers:
            raise ArgumentError(f"Invalid trigger: {trig}")
        if len(args) <= 1:
            client.send_ooc(f'Call "{client.area.triggers[trig]}" on trigger "{trig}"')
            return
        val = args[1]
        client.area.triggers[trig] = val
        client.send_ooc(f'Changed to Call "{val}" on trigger "{trig}"')


@command(Arg("arg", rest=True, default="", help="<Timer_ID> <Format>"))
def ooc_cmd_format_timer(client, arg):
    """
    - Format the timer in the current area or hub.
    - Example of format: Time Left: hh:mm
    - Default format: hh:mm:ss.zzz
    Usage: /format_timer <Timer_iD> <Format>
    """
    args = shlex.split(arg)
    try:
        args[0] = int(args[0])
    except:
        return
    if args[0] == 0:
        if client.is_mod or client in client.area.area_manager.owners:
            timer = client.area.area_manager.timer
        else:
            client.send_ooc("You cannot change timer 0 format if you are not GM")
            return
    else:
        if client.is_mod or client in client.area.area_manager.owners or client in client.area.owners:
            timer = client.area.timers[args[0] - 1]
        else:
            client.send_ooc("You cannot change timer format if you are at least CM")
            return
    timer.format = " ".join(args[1:])
    if timer.format == "":
        timer.format = "hh:mm:ss.zzz"
        client.send_ooc("Resetting timer format to default.")
    if timer.set:
        if timer.started:
            current_time = timer.target - arrow.get()
            current_time = int(current_time.total_seconds()) * 1000
        else:
            current_time = int(timer.static.total_seconds()) * 1000
        if args[0] == 0:
            client.area.area_manager.sync_timer(args[0])
        else:
            client.area.sync_timer(args[0])
    client.send_ooc(f"Timer {args[0]} format: '{timer.format}'")


@command(Arg("arg", rest=True, default="", help="<Timer_ID> <Interval>"))
def ooc_cmd_timer_interval(client, arg):
    """
    Set timer interval
    If timer interval is not written than will show default timer interval (16ms)
    Example: /timer_interval 1 15m
    Usage: /timer_interval <Timer_ID> <Interval>
    """
    args = shlex.split(arg)
    try:
        args[0] = int(args[0])
    except:
        raise ArgumentError("Timer ID should be an integer")
    if args[0] == 0:
        if client.is_mod or client in client.area.area_manager.owners:
            timer = client.area.area_manager.timer
        else:
            client.send_ooc("You cannot change timer 0 interval if you are not GM")
            return
    else:
        if client.is_mod or client in client.area.area_manager.owners or client in client.area.owners:
            timer = client.area.timers[args[0] - 1]
        else:
            client.send_ooc("You cannot change timer interval if you are at least CM")
            return
    try:
        if len(args) == 1:
            timer.interval = 16
        else:
            timer.interval = pytimeparse.parse(args[1]) * 1000
    except:
        raise ArgumentError("Interval value not valid!")
    if timer.set:
        client.send_timer_set_interval(args[0], timer)
    client.send_ooc(f"Timer {args[0]} interval is set to '{args[1]}'")


@command(Arg("tog", bool, default=None, help="on/off"))
def ooc_cmd_ooc_actions(client, tog):
    """
    Enable or disable IC actions being broadcast to OOC as well.
    tog can be `on`, `off` or empty.
    Usage: /ooc_actions [tog]
    """
    client.ooc_actions = not client.ooc_actions if tog is None else tog
    stat = "no longer see"
    if client.ooc_actions:
        stat = "now see"
    client.send_ooc(f"You will {stat} actions in OOC.")


@command(Arg("arg", rest=True, default="", help="sound path (e.g. sfx-name.ogg)"))
def ooc_cmd_sfx(client, arg):
    """
    Play a sound effect directly without associating it with an IC message.
    Usage: /sfx <sound_path>
    """
    if arg == "":
        raise ArgumentError("sound_path can't be empty. Usage: /sfx <sound_path>")
    is_mod = client.is_mod or client in client.area.owners
    # Only incur cooldowns etc. on mods.
    if not is_mod:
        if client.char_id <= -1 or client.char_id == None:
            raise ClientError("You can't play sfx when you're a spectator and not a CM/GM!")
        if not client.can_sfx():
            raise ClientError("You need to wait before playing sfx again!")
    target_areas = [client.area]
    target_players = None
    if len(client.broadcast_list) > 0 and is_mod:
        try:
            a_list = ", ".join([str(a.id) for a in client.broadcast_list])
            if client.broadcast_type == BroadcastType.PLAYER:
                target_players = client.broadcast_list
                client.send_ooc(f"Broadcasting to players {a_list}")
            else:
                target_areas = client.broadcast_list
                client.send_ooc(f"Broadcasting to areas {a_list}")
        except:
            client.send_ooc(
                "Your broadcast list is invalid! Do /clear_broadcast to reset it and /broadcast <id(s)> to set a new one."
            )
            return
    if target_players is not None:
        for c in target_players:
            # Plays on unused music layer 3 (max channel)
            c.send_command("MC", f"../general/{arg}", -1, "", 0, 3, 0)
            c.send_ooc(f"[{client.id}] {client.showname} has played sfx '{arg}'.")
    else:
        for area in target_areas:
            # Plays on unused music layer 3 (max channel)
            area.send_command("MC", f"../general/{arg}", -1, "", 0, 3, 0)
            area.broadcast_ooc(f"[{client.id}] {client.showname} has played sfx '{arg}'.")
            for a in area.broadcast_list:
                # Plays on unused music layer 3 (max channel)
                a.send_command("MC", f"../general/{arg}", -1, "", 0, 3, 0)
                a.broadcast_ooc(f"[{client.id}] {client.showname} has played sfx '{arg}'.")
    client.set_sfx_delay()
    database.log_area("sfx", client, client.area, message=f"has played sfx {arg}")


@mod_only(area_owners=True)
@command(Arg("var", rest=True, default="", help="variable currently stored in the area."))
def ooc_cmd_get_variable(client, var):
    """
    Get the value of the variable by name in the current area.
    If <var> is blank you'll be shown all variables that are set in current area.
    Usage: /get_variable <var>
    """
    if var == "":
        text = "Current variables in area:\n"
        for key, value in client.area.variables.items():
            text += f"\nVariable: {key}, Value: {value}"
        client.send_ooc(text)
        return
    if var in client.area.variables:
        client.send_ooc(f"Variable {var} is set to {client.area.variables[var]}.")
    else:
        raise ClientError(f"Variable {var} is not set!")


@mod_only(area_owners=True)
@command(
    Arg("var", default="", help="variable name"),
    Arg("value", rest=True, default="", help="value to set it to")
)
def ooc_cmd_set_variable(client, var, value):
    """
    Set the current area's variable <var> to value <value>.
    <expr> can either be a value, like 10, or an expression, like 10+10, x+5, etc.
    Usage: /set_variable <var> <value>
    """
    if var == "":
        raise ClientError("Variable can't be empty!")
    client.area.variables[var] = value
    client.send_ooc(f"Successfully set Variable: {var} to Value: {value}")


@mod_only(area_owners=True)
@command(
    Arg("var", default="", help="variable name"),
    Arg("expr", rest=True, default="", help="value to set it to, or an expression (10+10, x+5, etc.)")
)
def ooc_cmd_evaluate_variable(client, var, expr):
    """
    Evaluate the current area's variable <var> using the <expr> expression.
    <expr> can either be a value, like 10, or an expression, like 10+10, x+5, etc.
    Usage: /evaluate_variable <var> <expr>
    """
    variables = getattr(client.area, "variables", {})
    value = resolve_value(expr, variables)
    client.area.variables[var] = value
    client.send_ooc(f"Successfully set Variable: {var} to Value: {value}")

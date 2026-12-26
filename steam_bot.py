"""Telegram bot for Steam deals, price alerts and game details."""
import html
import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests

TOKEN = os.environ.get("BOT_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"

# Public Steam store endpoints. No key needed, but Valve does not officially
# document them, so they can change without notice.
STORE = "https://store.steampowered.com/api"
COUNTRY = "in"  # "in" = India (INR), "us" = USA (USD)

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_TIME = "09:00"  # daily deals time (IST)
WATCH_EVERY_MINUTES = 60  # how often watched games are checked
MAX_WATCH = 20  # watched games per user

FOLDER = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(FOLDER, "users.json")
OLD_FILE = os.path.join(FOLDER, "subscribers.json")

BUTTONS = {
    "🔥 Today's Deals": "/deals",
    "⭐ My Watchlist": "/watchlist",
    "⚙️ My Settings": "/settings",
    "❓ Help": "/help",
}
KEYBOARD = {
    "keyboard": [
        [{"text": "🔥 Today's Deals"}, {"text": "⭐ My Watchlist"}],
        [{"text": "⚙️ My Settings"}, {"text": "❓ Help"}],
    ],
    "resize_keyboard": True,
}

HELP = (
    "Find deals\n"
    "/deals - current discounts\n"
    "/deals 50 - 50% off or more\n"
    "/under 500 - deals priced 500 or less\n"
    "/price <name> - price of a game\n"
    "/info <name> - game details\n\n"
    "Price drop alerts\n"
    "/watch <name> - alert me when it is on sale\n"
    "/watchlist - games I am watching\n"
    "/unwatch <number> - stop watching\n\n"
    "Daily deals\n"
    "/subscribe - start\n"
    "/unsubscribe - stop\n"
    "/settime 08:30 - choose time (IST)\n"
    "/mindiscount 50 - choose minimum discount\n"
    "/settings - see my settings"
)


# ---------- saved data ----------

def new_user():
    return {"subscribed": False, "time": DEFAULT_TIME, "min_discount": 0,
            "last_sent": "", "seen": [], "watch": {}}


def load_users():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, encoding="utf-8") as f:
            return json.load(f)
    users = {}
    if os.path.exists(OLD_FILE):  # keep subscribers from the earlier version
        with open(OLD_FILE, encoding="utf-8") as f:
            for chat_id, last_sent in json.load(f).items():
                users[chat_id] = new_user()
                users[chat_id].update(subscribed=True, last_sent=last_sent)
    return users


def save_users(users):
    temp = DATA_FILE + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)
    os.replace(temp, DATA_FILE)


# ---------- Telegram ----------

def telegram(method, payload):
    response = requests.post(f"{API}/{method}", json=payload, timeout=20)
    response.raise_for_status()


def send(chat_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "text": text}
    if keyboard:
        payload["reply_markup"] = keyboard
    telegram("sendMessage", payload)


def send_game(chat_id, caption, image, url):
    button = {"inline_keyboard": [[{"text": "Open on Steam", "url": url}]]}
    if image:
        try:
            telegram("sendPhoto", {"chat_id": chat_id, "photo": image,
                                   "caption": caption, "reply_markup": button})
            return
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 403:
                raise
    send(chat_id, caption, button)


# ---------- Steam ----------

def get_json(path, params):
    params = {"cc": COUNTRY, "l": "english", **params}
    response = requests.get(f"{STORE}/{path}", params=params, timeout=15)
    response.raise_for_status()
    return response.json()


def store_url(item_id, item_type=0):
    kind = {1: "sub", 2: "bundle"}.get(item_type, "app")
    return f"https://store.steampowered.com/{kind}/{item_id}/"


def money(amount, currency):
    # Steam sends prices multiplied by 100
    symbol = {"INR": "₹", "USD": "$"}.get(currency, currency + " ")
    return f"{symbol}{amount / 100:,.2f}"


def price_line(final, original, discount, currency):
    if discount:
        return (f"{discount}% off: {money(final, currency)} "
                f"(was {money(original, currency)})")
    return f"Price: {money(final, currency)} (no discount right now)"


def game_price_line(game):
    price = game.get("price_overview")
    if price:
        return price_line(price["final"], price["initial"],
                          price["discount_percent"], price["currency"])
    return "Free to play" if game.get("is_free") else "Price not available yet"


def get_deals(min_discount=0):
    items = get_json("featuredcategories", {}).get("specials", {}).get("items", [])
    deals = {}
    for game in items:
        if game.get("discounted") and game.get("discount_percent", 0) >= min_discount:
            deals[game["id"]] = game
    return sorted(deals.values(), key=lambda g: g["discount_percent"], reverse=True)


def get_game(app_id):
    entry = get_json("appdetails", {"appids": app_id}).get(str(app_id), {})
    return entry["data"] if entry.get("success") else None


def find_game(chat_id, name):
    """Return (app_id, details, other_names), or None after telling the user."""
    found = get_json("storesearch/", {"term": name})
    games = [g for g in found.get("items", []) if g.get("type") == "app"]
    game = get_game(games[0]["id"]) if games else None
    if game is None:
        send(chat_id, "Game not found. Check the spelling.")
        return None
    return games[0]["id"], game, [g["name"] for g in games[1:4]]


def send_deal(chat_id, deal):
    line = price_line(deal["final_price"],
                      deal.get("original_price") or deal["final_price"],
                      deal["discount_percent"], deal["currency"])
    send_game(chat_id, f"{deal['name']}\n{line}", deal.get("header_image"),
              store_url(deal["id"], deal.get("type", 0)))
    time.sleep(0.5)  # avoid Telegram's rate limit


def send_deals(chat_id, deals):
    if not deals:
        send(chat_id, "No matching deals in Steam's featured list right now.")
    for deal in deals[:10]:
        send_deal(chat_id, deal)


# ---------- commands ----------

def show_price(chat_id, name):
    found = find_game(chat_id, name)
    if not found:
        return
    app_id, game, others = found
    caption = f"{game['name']}\n{game_price_line(game)}"
    if others:
        caption += "\n\nOther matches:\n" + "\n".join(others)
    send_game(chat_id, caption, game.get("header_image"), store_url(app_id))


def show_info(chat_id, name):
    found = find_game(chat_id, name)
    if not found:
        return
    app_id, game, _ = found
    genres = ", ".join(g["description"] for g in game.get("genres", [])) or "n/a"
    released = game.get("release_date", {}).get("date") or "n/a"
    score = game.get("metacritic", {}).get("score", "n/a")
    about = html.unescape(game.get("short_description", ""))[:500]
    caption = (f"{game['name']}\n{game_price_line(game)}\n\n"
               f"Genre: {genres}\nReleased: {released}\n"
               f"Metacritic: {score}\n\n{about}")
    send_game(chat_id, caption, game.get("header_image"), store_url(app_id))


def watch(chat_id, user, name):
    found = find_game(chat_id, name)
    if not found:
        return
    app_id, game, _ = found
    if game.get("is_free"):
        send(chat_id, f"{game['name']} is free to play, nothing to watch.")
        return
    if str(app_id) not in user["watch"] and len(user["watch"]) >= MAX_WATCH:
        send(chat_id, f"You can watch up to {MAX_WATCH} games. Remove one first.")
        return
    price = game.get("price_overview") or {}
    # Remember a sale that is already running, so it is not announced again
    notified = price.get("final") if price.get("discount_percent") else None
    user["watch"][str(app_id)] = {"name": game["name"], "notified": notified}
    send(chat_id, f"Watching {game['name']}\n{game_price_line(game)}\n\n"
                  "I will message you when a new sale price appears.")


def show_watchlist(chat_id, user):
    if not user["watch"]:
        send(chat_id, "Your watchlist is empty. Try: /watch elden ring")
        return
    lines = [f"{i}. {item['name']}"
             for i, item in enumerate(user["watch"].values(), 1)]
    send(chat_id, "Your watchlist:\n" + "\n".join(lines) +
                  "\n\nRemove one with /unwatch <number>")


def unwatch(chat_id, user, number):
    ids = list(user["watch"])
    if number.isdecimal() and 1 <= int(number) <= len(ids):
        removed = user["watch"].pop(ids[int(number) - 1])
        send(chat_id, f"Stopped watching {removed['name']}.")
    else:
        send(chat_id, "Send /watchlist, then /unwatch <number>.")


def skip_today_if_passed(user):
    """If today's time is already over, start from tomorrow."""
    now = datetime.now(IST)
    if now.strftime("%H:%M") >= user["time"]:
        user["last_sent"] = str(now.date())
    else:
        user["last_sent"] = ""


def show_settings(chat_id, user):
    send(chat_id, f"Daily deals: {'on' if user['subscribed'] else 'off'}\n"
                  f"Time: {user['time']} IST\n"
                  f"Minimum discount: {user['min_discount']}%\n"
                  f"Watched games: {len(user['watch'])}")


def run_command(chat_id, user, command, argument):
    number = argument.rstrip("%").lstrip("₹")

    if command == "/deals":
        if argument and not number.isdecimal():
            send(chat_id, "Use a number, for example: /deals 50")
        else:
            send_deals(chat_id, get_deals(int(number or 0)))
    elif command == "/under":
        if not number.isdecimal():
            send(chat_id, "Use a number, for example: /under 500")
        else:
            limit = int(number) * 100
            send_deals(chat_id,
                       [d for d in get_deals() if d["final_price"] <= limit])
    elif command in ("/price", "/info", "/watch"):
        if not argument:
            send(chat_id, f"Type a game name, for example: {command} elden ring")
        elif command == "/price":
            show_price(chat_id, argument)
        elif command == "/info":
            show_info(chat_id, argument)
        else:
            watch(chat_id, user, argument)
    elif command == "/watchlist":
        show_watchlist(chat_id, user)
    elif command == "/unwatch":
        unwatch(chat_id, user, argument)
    elif command == "/subscribe":
        user["subscribed"] = True
        skip_today_if_passed(user)
        send(chat_id, f"Subscribed! New deals arrive daily at {user['time']} IST.")
    elif command == "/unsubscribe":
        user["subscribed"] = False
        send(chat_id, "Daily deals stopped.")
    elif command == "/settime":
        try:
            chosen = datetime.strptime(argument, "%H:%M").strftime("%H:%M")
        except ValueError:
            send(chat_id, "Use 24-hour time, for example: /settime 18:30")
            return
        user["time"] = chosen
        skip_today_if_passed(user)
        note = "" if user["subscribed"] else " Send /subscribe to turn alerts on."
        send(chat_id, f"Daily time set to {chosen} IST.{note}")
    elif command == "/mindiscount":
        if number.isdecimal() and int(number) <= 100:
            user["min_discount"] = int(number)
            send(chat_id, f"Daily deals will be {number}% off or more.")
        else:
            send(chat_id, "Use 0 to 100, for example: /mindiscount 50")
    elif command == "/settings":
        show_settings(chat_id, user)
    else:
        send(chat_id, HELP, KEYBOARD)


def handle(message, users):
    chat_id = str(message["chat"]["id"])
    text = message.get("text", "").strip()
    words = BUTTONS.get(text, text).split(maxsplit=1)
    if not words:
        return
    command = words[0].split("@")[0].lower()
    argument = words[1].strip() if len(words) > 1 else ""
    user = users.setdefault(chat_id, new_user())

    try:
        run_command(chat_id, user, command, argument)
    except (requests.RequestException, ValueError, KeyError) as e:
        # Print only the error type: the full message can contain your token
        print("Command failed:", type(e).__name__)
        send(chat_id, "Something went wrong. Please try again in a minute.")
    finally:
        save_users(users)


# ---------- automatic messages ----------

def forget_if_blocked(users, chat_id, error):
    response = getattr(error, "response", None)
    if response is not None and response.status_code == 403:
        users.pop(chat_id, None)  # user blocked the bot
    else:
        print("Alert failed, will retry:", type(error).__name__)


def send_daily_deals(users):
    now = datetime.now(IST)
    today, clock = str(now.date()), now.strftime("%H:%M")
    for chat_id, user in list(users.items()):
        if (not user["subscribed"] or user["last_sent"] == today
                or clock < user["time"]):
            continue
        try:
            # A game shows again only if its price changes
            fresh = [d for d in get_deals(user["min_discount"])
                     if f"{d['id']}:{d['final_price']}" not in user["seen"]]
            if not fresh:
                send(chat_id, "No new deals for you today.")
            for deal in fresh[:5]:
                send_deal(chat_id, deal)
                user["seen"].append(f"{deal['id']}:{deal['final_price']}")
            user["seen"] = user["seen"][-300:]
            user["last_sent"] = today
        except (requests.RequestException, ValueError, KeyError) as e:
            forget_if_blocked(users, chat_id, e)
        save_users(users)


def check_watchlists(users):
    cache = {}  # check each game once, even if many users watch it
    for chat_id, user in list(users.items()):
        for app_id, item in list(user["watch"].items()):
            try:
                if app_id not in cache:
                    cache[app_id] = get_game(app_id)
                    time.sleep(1)  # be gentle with Steam
                game = cache[app_id]
                if game is None:
                    continue
                price = game.get("price_overview") or {}
                if not price.get("discount_percent"):
                    item["notified"] = None  # sale over, alert on the next one
                elif price["final"] != item["notified"]:
                    send_game(chat_id,
                              f"Price drop! {game['name']}\n{game_price_line(game)}",
                              game.get("header_image"), store_url(app_id))
                    item["notified"] = price["final"]
            except (requests.RequestException, ValueError, KeyError) as e:
                forget_if_blocked(users, chat_id, e)
                if chat_id not in users:
                    break
    save_users(users)


def main():
    if not TOKEN:
        raise SystemExit("Set the BOT_TOKEN environment variable first.")
    users = load_users()
    save_users(users)
    offset = 0
    next_watch_check = 0
    print("Bot is running. Press Ctrl+C to stop.")
    while True:
        try:
            response = requests.get(
                f"{API}/getUpdates",
                params={"offset": offset, "timeout": 30},
                timeout=40,
            )
            response.raise_for_status()
            for update in response.json()["result"]:
                offset = update["update_id"] + 1
                if "message" in update:
                    handle(update["message"], users)
            send_daily_deals(users)
            if time.time() >= next_watch_check:
                check_watchlists(users)
                next_watch_check = time.time() + WATCH_EVERY_MINUTES * 60
        except requests.RequestException as e:
            print("Network error:", type(e).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
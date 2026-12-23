# simulation/config.py
# ============================================================
# All tunable numbers live here.
# Change these to experiment, no need to touch any other file.
#
# Time: the market moves in ticks, 10 ticks = 1 second at 1x speed.
# Percentages are written as fractions: 0.01 means 1%.
# Settings that differ between a calm and a wild market are in
# MODE_SETTINGS at the bottom.
# ============================================================

# --- Market ---
MARKET_MODE     = "wild"    # "calm" or "wild", picks a group from MODE_SETTINGS
INITIAL_PRICE   = 100.0     # starting price of the asset
CANDLE_SIZE     = 50        # how many ticks form one candle (5 seconds at 1x)
TICKS_PER_SECOND = 10       # ticks per real second at 1x speed
MAX_PRICE_DISTANCE = 0.10   # no trade is further than this from the price at the start of the tick. While paused
                            # the range stays the same. Quotes outside it do not count for the middle price

# --- Simulation ---
SIM_TICKS       = 5000      # ticks for engine.run() when no number is given
RANDOM_SEED     = None      # None = a new market each time. A number like 42 = always the same market

# --- Memory limits (the live market can run for hours) ---
MAX_TRADES      = 50_000    # newest trades kept
MAX_PRICES      = 5_000     # newest trade prices kept
MAX_CANDLES     = 100_000   # closed candles kept (about 140 hours at 1x)
MAX_EVENTS      = 1_000     # newest events kept
GROUP_VOLUME_WINDOW = 100   # "bought"/"sold" per group cover this many ticks

# --- Live server ---
SERVER_HOST     = "127.0.0.1"   # only this computer can connect
SERVER_PORT     = 8000
SPEEDS          = (1, 5, 20)    # speed buttons
FRAMES_PER_SECOND = 10          # screen updates per second
BOOK_BUCKET     = 0.05          # order book bars are grouped in price steps of this size
BOOK_VIEW_RANGE = 0.04          # how far from the price the book view goes, each side
WARMUP_CANDLES  = 120           # candles already played when the page opens, so the chart is not empty
MAX_CANDLES_SENT = 2000         # newest candles sent when a page connects
MAX_BOOK_HISTORY = 600          # past order books kept for the chart background
BIG_TRADE_SIZE  = 130           # one order that trades this many shares gets a circle, about 2 to 6 per minute
MAX_BIG_TRADES  = 400           # newest big trades kept for the chart

# --- True value (the hidden "real worth" that only informed traders can see) ---
VALUE_VOL_MEMORY    = 0.9995    # how slowly calm and busy periods change (closer to 1 = slower)
VALUE_VOL_SWING     = 0.60      # how different calm and busy periods are (0 = always the same)
VALUE_HOME_PULL     = 0.000003  # very weak pull to INITIAL_PRICE, so hours of running stay sane

# --- Market makers: always offer to buy and sell ---
NUM_MARKET_MAKERS   = 3
MM_INITIAL_CASH     = 5_000_000.0
MM_ORDER_SIZE       = 12        # shares at the best price, deeper levels are bigger
MM_MAX_INVENTORY    = 1500      # position at which the quotes lean the most
MM_LEVELS           = 12        # price levels quoted on each side
MM_SIZE_GROWTH      = 3.0       # each deeper level adds this many times MM_ORDER_SIZE
MM_FAST_LEVELS      = 3         # levels closest to the price, replaced every tick
MM_SLOW_REFRESH     = 10        # deeper levels are replaced every this many ticks
MM_FOLLOW           = 0.25      # how fast a maker moves its price toward the market (0-1)
MM_LEAN             = 1.5       # biggest shift because of the position, counted in half-spreads

# --- Retail traders: noise, FOMO and panic ---
NUM_RETAIL_TRADERS  = 40
RETAIL_INITIAL_CASH = 30_000.0
RETAIL_INITIAL_SHARES = 300     # they need shares before they can sell
RETAIL_ACTIVITY_RATE    = 0.06  # chance to act each tick
RETAIL_AGGRESSION       = 0.5   # 0 = all limit orders, 1 = all market orders
RETAIL_MAX_ORDER_SIZE   = 12
RETAIL_ORDER_LIFE       = 40    # ticks until a normal waiting order expires
RETAIL_ROUND_CHANCE     = 0.50  # chance that a waiting order goes to a round price
RETAIL_ROUND_STEP       = 0.50  # which prices count as round
RETAIL_ROUND_SIZE_BOOST = 8     # round-price orders are bigger, up to this many times
RETAIL_ROUND_LIFE       = 3000  # ticks until a round-price order expires
RETAIL_MAX_ROUND_ORDERS = 4     # so one trader does not lock up all its money

# --- Trend followers: buy what rises, sell what falls ---
NUM_TREND_FOLLOWERS     = 6
TREND_INITIAL_CASH      = 200_000.0
TREND_ACTIVITY_RATE     = 0.08
TREND_POSITION          = 150   # biggest position each one takes, long or short
TREND_MAX_ORDER_SIZE    = 30

# --- Informed traders: know the true value, with a personal error ---
NUM_INFORMED_TRADERS    = 6
INFORMED_INITIAL_CASH   = 20_000_000.0  # enough to buy INFORMED_MAX_INVENTORY shares, also when the price is high
INFORMED_ACTIVITY_RATE  = 0.7
INFORMED_MAX_ORDER_SIZE = 150
INFORMED_MAX_INVENTORY  = 100_000 # biggest position, long or short. If they are all full, nobody pulls the price back
INFORMED_RETHINK_CHANCE = 0.002 # chance per tick to form a new opinion

# --- What traders notice ---
MOMENTUM_WINDOW     = 30        # ticks looked back for FOMO and panic
TREND_WINDOW        = 400       # ticks looked back by trend followers
WALL_REACTION       = True      # do traders react to walls they see (can be switched live)
WALL_SCAN_TICKS     = 5         # look for walls every this many ticks
WALL_MIN_SIZE       = 700       # a level smaller than this is never called a wall
WALL_SIZE_RATIO     = 5         # and it must be this many times a normal level
WALL_CROWD_ORDERS   = 10        # a wall made of at least this many orders is a "crowd wall"
WALL_SEE_RANGE      = 0.012     # traders only care about walls this close to the price
WALL_REACT_CHANCE   = 0.35      # chance that an acting trader reacts to a wall
WALL_BREAK_TICKS    = 60        # how long traders chase after a wall breaks

# --- Whales ---
NUM_WHALES          = 2         # whales that act on their own
WHALE_INITIAL_CASH  = 20_000_000.0
WHALE_MAX_POSITION  = 5000      # a whale near this position prefers the other side
WHALE_DEFAULT_SIZE  = 2000      # default size for the whale buttons
WHALE_MAX_SIZE      = 20_000    # biggest size for the whale buttons
WHALE_WALL_EVERY    = 1200      # average ticks between walls (all whales together)
WHALE_SPOOF_EVERY   = 1700      # same for fake walls
WHALE_SPLIT_EVERY   = 1300      # same for split orders
WHALE_ICEBERG_EVERY = 1500      # same for icebergs
WHALE_MARKET_EVERY  = 5000      # same for large market orders
WHALE_WALL_LIFE     = 3000      # ticks a wall stays
WHALE_SPOOF_LIFE    = 900       # ticks a fake wall stays at most
WHALE_SPOOF_ESCAPE  = 0.0015    # a fake wall is cancelled when the price gets this close
WHALE_SPLIT_PARTS   = 50        # a split order is cut in about this many pieces
WHALE_SPLIT_GAP     = 10        # average ticks between two pieces
WHALE_ICEBERG_PARTS = 20        # an iceberg shows 1 / this of its size
WHALE_ICEBERG_LIFE  = 3000      # ticks before an iceberg gives up
WHALE_BUTTON_MAX_POSITION = 200_000 # most shares each button whale can hold or owe, running orders included
WHALE_WRONG_SIDE_ROOM = 0.005   # a whale button order may be this far on the wrong side of the last price, so it fits in the spread
WHALE_REST_TICKS    = 300       # a button whale waits this long after its last action, then trades back to zero
WHALE_TRADE_BACK_RATE = 0.0005  # share of its position it trades back per tick (half is gone after about 1400 ticks)
WHALE_TRADE_BACK_MIN = 2        # but at least this many shares per tick, so it really gets to zero

# --- Player (trading game) ---
PLAYER_START_CASH   = 10_000.0
PLAYER_MAX_LEVERAGE = 1.0       # 1.0 = positions can never be worth more than your equity
PLAYER_MARGIN_CALL  = 0.30      # a position is closed by force when your equity is less than this share of its value.
                                # Keep it well below 1 / PLAYER_MAX_LEVERAGE, or a new full position is closed at once

# ============================================================
# Calm and wild market. These are added to the settings above.
# ============================================================
MODE_SETTINGS = {
    "calm": {
        "VALUE_VOLATILITY":   0.00006,  # normal size of a true value move per tick
        "VALUE_JUMP_CHANCE":  0.00008,  # chance per tick of sudden news
        "NEWS_JUMP_SIZE":     0.004,    # normal size of a news jump
        "MM_SPREAD":          0.01,     # half-spread, distance from the middle to the first quote
        "MM_LEVEL_STEP":      0.03,     # price distance between levels near the middle
        "MM_IMPACT":          0.000012, # how much one filled share moves a maker's price
        "INFORMED_BIAS":      0.0010,   # normal size of an informed trader's error
        "INFORMED_SHARES_PER_PERCENT": 2500,  # position wanted when the price is 1% wrong
        "MOMENTUM_SCALE":     0.0015,   # a move of this size feels strong to the crowd
        "RETAIL_FOMO":        0.20,     # how much the crowd follows the last move (0-0.5)
        "TREND_THRESHOLD":    0.0017,   # trend followers ignore smaller moves
        "WHALE_SIZE":         1500,     # normal size of a whale order
        "WHALE_WALL_SIZE":    3500,     # normal size of a whale wall
        "WHALE_WALL_DISTANCE": 0.004,   # normal distance from the price to a new wall
    },
    "wild": {
        "VALUE_VOLATILITY":   0.00028,
        "VALUE_JUMP_CHANCE":  0.00015,
        "NEWS_JUMP_SIZE":     0.015,
        "MM_SPREAD":          0.02,
        "MM_LEVEL_STEP":      0.06,
        "MM_IMPACT":          0.000026,
        "INFORMED_BIAS":      0.0025,
        "INFORMED_SHARES_PER_PERCENT": 1500,
        "MOMENTUM_SCALE":     0.004,
        "RETAIL_FOMO":        0.28,
        "TREND_THRESHOLD":    0.004,
        "WHALE_SIZE":         2500,
        "WHALE_WALL_SIZE":    5000,
        "WHALE_WALL_DISTANCE": 0.008,
    },
}

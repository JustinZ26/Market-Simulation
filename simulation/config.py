# simulation/config.py
# ============================================================
# All tunable numbers live here.
# Change these to experiment — no need to touch any other file.
# ============================================================

# --- Market ---
INITIAL_PRICE   = 100.0     # starting price of the asset
CANDLE_SIZE     = 10        # how many ticks form one OHLC candle

# --- Simulation ---
SIM_TICKS       = 5000       # total number of ticks to run
RANDOM_SEED     = 42        # set to None for a different run each time

# --- Market Makers ---
NUM_MARKET_MAKERS   = 2
MM_INITIAL_CASH     = 50_000.0
MM_SPREAD           = 0.10      # half-spread posted on each side
MM_ORDER_SIZE       = 10
MM_MAX_INVENTORY    = 50

# --- Retail Traders ---
NUM_RETAIL_TRADERS  = 15
RETAIL_INITIAL_CASH = 5_000.0
RETAIL_ACTIVITY_RATE    = 0.35  # probability of acting each tick
RETAIL_AGGRESSION       = 0.5   # 0 = all limit orders, 1 = all market orders
RETAIL_MAX_ORDER_SIZE   = 5
RETAIL_MOMENTUM_WINDOW  = 5

# --- Informed Traders ---
NUM_INFORMED_TRADERS    = 4
INFORMED_INITIAL_CASH   = 100_000.0
INFORMED_CONVICTION     = 0.4
INFORMED_VALUE_DRIFT    = 0.05  # how much fair_value shifts per tick
INFORMED_MAX_ORDER_SIZE = 8
INFORMED_MAX_INVENTORY  = 200   # hard cap on shares any informed trader can hold
INFORMED_ACTIVITY_RATE  = 0.5

# Fair values for each informed trader — spread above and below initial price
# so some are bullish and some bearish at the start
INFORMED_FAIR_VALUES = [102.0, 98.0, 103.5, 97.0]
# How it works

## The one key idea

**Nobody sets the price.** It is simply the price of the last trade. It moves when the orders waiting around it are used up or cancelled.

## The order book

There are two ways to trade:

- **Limit order:** "I buy, but only at 99.50 or cheaper." It waits in the order book.
- **Market order:** "I buy now, at the best price I can get." It uses up the waiting orders, cheapest first.

If only 100 shares wait at 100.00 and someone buys 500 at once, the other 400 trade at higher prices. That is how a big order moves the price.

There is one safety rule: within one tick (a tenth of a second at 1x speed), no trade can be more than 10% away from the price at the start of the tick. What a market order cannot trade is dropped. Real exchanges have similar rules, because otherwise one silly order far away ("sell at 900" or "sell at 1") could be hit when the book is nearly empty, and the price would jump there for no good reason. Big crashes are still possible, they just need more than one tick. While the market is paused no tick passes, so all your clicks together move the price at most 10%.

At the same price, the oldest order goes first. The code is in `core/orderbook.py`.

## What a wall is

A wall is a price with far more waiting orders than its neighbours. The price has trouble getting past it, because all of it must be bought or sold first. There are three kinds here:

- **Whale wall:** one huge order.
- **Fake wall:** a whale places it to scare others and cancels it when the price comes close. In real markets this is called spoofing, and it is often illegal.
- **Crowd wall:** many small orders at a round price such as 100.00 or 100.50. No one plans it.

When "Traders react to walls" is on, some traders place orders just in front of a wall, or chase the price after it breaks. When it is off, a wall is only a pile of orders. Comparing the two shows how much of a wall's power is psychology.

## Why whales hide

A visible huge order warns everyone, and the price runs away from it. So whales often use:

- **Split orders:** many small orders over time.
- **Icebergs:** only a small part is visible, and it refills when it is used up.

## Why the price moves at all

There is a hidden **true value** that wanders randomly and sometimes jumps, which is news. Informed traders see it with a small personal error, and buy when the price is too low or sell when it is too high. Everyone else reacts to what they see on the screen.

Think of the informed traders as a rubber band between the price and the true value. A whale can stretch the band, and then it pulls the price back. But when they push back they take the other side of the whale's trades, so they fill up with shares. If they are full, the band snaps and the price runs away. Three things prevent that: they can hold a lot, the whales behind the buttons slowly trade back to zero after 30 seconds of rest, and each of those whales can have at most 200,000 shares, bought or sold short. In a real market nobody can borrow endless shares either.

## Margin calls and short squeezes

When you go short, you sell borrowed shares and must buy them back later. If the price doubles, buying back costs double, so you can lose more than you started with. A broker does not wait for that. When your account is worth less than 30% of the position, it buys the shares back for you, whether you like it or not. This is a **margin call**.

Example: with $10,000 you short 100 shares at 100. At a price of about 154, buying back costs $15,400 of the $20,000 you now have in cash. The $4,600 left is just under 30%, so the position is closed.

The forced buying also pushes the price up a little. If many traders are short at once, each margin call can trigger the next one. That is a **short squeeze**. Here only you can get a margin call, so you can feel it but not start a chain.

## One tick

The market moves in ticks, 10 per second at 1x speed. In each tick (`step()` in `simulation/engine.py`):

1. Expired orders are removed.
2. The true value moves a little.
3. The engine works out what traders can see: recent moves, walls, broken walls.
4. All traders act, in random order so nobody is always first.
5. If your position lost too much, it is closed (margin call).
6. Every 50 ticks a candle closes.

Orders expire because of a real bug: in the first version they never did. About 28,000 old orders piled up on both sides, and the price was trapped.

## From market to screen

`server/` runs the market in real time and sends the page about 10 updates per second over a WebSocket, a connection that stays open. The page in `web/` draws them. Your clicks go back the same way.

## Experiments to try

- Place a 5,000 sell wall just above the price, then release good news. Does it hold?
- Do it again with "Traders react to walls" off.
- Go short with all your money, then let the whale buy 20,000 again and again. When does the margin call come?
- Send a 20,000 market order. Watch the spike, and who pushes the price back.
- Buy the same size as a split order. How much less does the price move?

Or change `simulation/config.py` and restart:

- `NUM_INFORMED_TRADERS = 0`: nobody knows the true value.
- `WHALE_TRADE_BACK_RATE = 0`: the button whales never trade back. Sell 20,000 eight times and the price stays too low.
- `WHALE_BUTTON_MAX_POSITION = 10_000_000`: the button whales have almost no limit. Start 60 split sell orders of 20,000 and the price falls to almost nothing, then stays wrong.
- `NUM_WHALES = 0`: only crowd walls are left, until you press the whale buttons.
- `RETAIL_ROUND_CHANCE = 0`: no more crowd walls.

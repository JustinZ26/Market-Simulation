import math
import random
from typing import Optional


class TrueValue:
    """
    What the asset is "really" worth. Only informed traders can see it.

    It moves in small random steps. Two things make it feel like a real market:
    - How big the steps are changes slowly, so there are quiet and busy periods.
    - Sometimes there is news, and the value jumps at once.

    The market price is NOT set from this number. It only follows because
    informed traders buy when the price is too low and sell when it is too high.
    """

    def __init__(self, start: float = 100.0, volatility: float = 0.0,
                 vol_memory: float = 0.9995, vol_swing: float = 0.0,
                 home_pull: float = 0.0, jump_chance: float = 0.0,
                 jump_size: float = 0.01, rng: Optional[random.Random] = None):
        self.value = start
        self.home = start
        self.base_volatility = volatility
        self.vol_memory = vol_memory
        self.vol_swing = vol_swing
        self.home_pull = home_pull
        self.jump_chance = jump_chance
        self.jump_size = jump_size
        self.rng = rng or random.Random()
        self._mood = 0.0    # below 0 = quiet period, above 0 = busy period
        # this keeps the average swing of _mood at vol_swing, whatever the memory is
        self._mood_step = vol_swing * math.sqrt(1 - vol_memory ** 2)

    @property
    def activity(self) -> float:
        """How busy the market is, 1.0 is normal. People trade more in busy periods."""
        return min(3.0, math.exp(self._mood))

    def step(self) -> Optional[str]:
        """Move one tick. Returns "good" or "bad" if there was news, else None."""
        rng = self.rng
        self._mood = self.vol_memory * self._mood + rng.gauss(0, self._mood_step)
        volatility = self.base_volatility * self.activity
        pull = self.home_pull * math.log(self.home / self.value)
        # exp() makes every move a percentage, so the value can never reach zero
        self.value *= math.exp(rng.gauss(0, volatility) + pull)

        if rng.random() < self.jump_chance:
            direction = rng.choice(("good", "bad"))
            self.jump(direction)
            return direction
        return None

    def jump(self, direction: str) -> float:
        """Sudden news. Returns the size of the jump (0.01 = 1%)."""
        size = self.jump_size * self.rng.uniform(0.8, 1.6)
        self.value *= math.exp(size if direction == "good" else -size)
        # news wakes everybody up, and it takes a while to calm down again
        self._mood = max(self._mood, self.vol_swing)
        return size

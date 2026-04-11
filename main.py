import sys
sys.path.insert(0, ".")

from simulation.engine import SimulationEngine
from analysis.visualizer import plot_dashboard

if __name__ == "__main__":
    # --- run the simulation ---
    engine = SimulationEngine()
    engine.run(verbose=True)

    # --- generate the dashboard chart ---
    # show=True  → pops up an interactive window (close it to exit)
    # save_path  → also saves a PNG file you can keep
    plot_dashboard(
        book=engine.book,
        actors=engine.actors,
        save_path="chart.png",
        show=True,
    )
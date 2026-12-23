import argparse
import sys

import simulation.config as cfg


def main():
    parser = argparse.ArgumentParser(description="A market you can watch, move and trade in.")
    parser.add_argument("--no-browser", action="store_true", help="start the server without opening the page")
    parser.add_argument("--port", type=port_number, help=f"port for the page (default {cfg.SERVER_PORT})")
    parser.add_argument("--mode", choices=["calm", "wild"], help="market mood at the start")
    parser.add_argument("--seed", type=seed_number, help="same seed, same market")

    # Each of these does one job and exits instead of starting the server.
    job = parser.add_mutually_exclusive_group()
    job.add_argument("--batch", action="store_true", help="run once and draw a chart, without the server")
    job.add_argument("--realism", action="store_true", help="compare the market with real Bitcoin data")
    job.add_argument("--fetch-real", action="store_true", help="download the real data for --realism again")
    args = parser.parse_args()

    if args.batch:
        return run_batch(args)
    if args.realism:
        from analysis.realism import run_report
        return run_report(cfg)
    if args.fetch_real:
        from analysis.realism import fetch_real
        return fetch_real()

    from server.run import run_server
    return run_server(cfg, port=args.port, mode=args.mode, seed=args.seed, open_browser=not args.no_browser)


def port_number(text):
    value = int(text)
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError("the port must be between 1 and 65535")
    return value


def seed_number(text):
    value = int(text)
    if not 0 <= value < 2**32:
        raise argparse.ArgumentTypeError("the seed must be between 0 and 4294967295")
    return value


def run_batch(args):
    # Imported here because matplotlib is slow to load and only this job needs it.
    from analysis.visualizer import plot_dashboard
    from simulation.engine import SimulationEngine

    engine = SimulationEngine(config=cfg, seed=args.seed, mode=args.mode)
    engine.run(verbose=True)
    plot_dashboard(book=engine.book, actors=engine.actors, save_path="chart.png", show=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

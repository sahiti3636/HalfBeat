import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "scripts"))
from bench_generation import sentence_done


def test_first_sentence_needs_something_after_it():
    assert not sentence_done("Sure, I can help.") and sentence_done("Sure, I can help. What")
    assert not sentence_done("It costs 4.50 rupees") and sentence_done('He said "yes." Then')

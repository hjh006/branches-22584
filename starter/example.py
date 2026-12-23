"""Print the diagnostic result for a pair of flags."""
from analysis import analyze
from syntax import BOOL, Arm, ctor, product


if __name__ == "__main__":
    flag = ctor("True")
    print(analyze(product(BOOL, BOOL), (
        Arm(10, ctor("Tuple", flag, None)),
        Arm(20, ctor("Tuple", None, flag)),
    )))

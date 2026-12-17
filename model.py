"""NEURIVA memory model: logistic regression that predicts the chance of recalling a card.

Neuroscience idea: the forgetting curve (recall falls with time, successful retrieval strengthens it).
AI idea: the weights are learned from each student's own reviews by gradient descent.
"""
import math

START = [2.0, -1.0, 1.2, -0.8]  # hand-chosen starting weights, not fitted to any dataset
TARGET = 0.8                    # review again before recall drops below 80%
RATE = 0.05                     # learning rate

def features(days, ok, fail):
    return [1.0, math.log2(days + 1), math.log2(ok + 1), math.log2(fail + 1)]

def predict(w, days, ok, fail):
    z = sum(a * b for a, b in zip(w, features(days, ok, fail)))
    return 1 / (1 + math.exp(-max(-30, min(30, z))))

def learn(w, days, ok, fail, remembered):
    error = (1 if remembered else 0) - predict(w, days, ok, fail)
    return [a + RATE * error * x for a, x in zip(w, features(days, ok, fail))]

def next_gap(w, ok, fail):
    gap = 1
    while gap < 60 and predict(w, gap + 1, ok, fail) >= TARGET:
        gap += 1
    return gap

def curve(w, ok, fail):
    """Points for an SVG line: 30 days across, 0 to 100% recall upwards."""
    return " ".join(f"{d * 10},{100 - predict(w, d, ok, fail) * 100:.1f}" for d in range(31))

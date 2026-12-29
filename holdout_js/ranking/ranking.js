function topScores(scores, count) {
  return [...scores].sort().reverse().slice(0, count);
}

module.exports = { topScores };

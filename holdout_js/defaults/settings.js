function volumeLabel(options) {
  const volume = options.volume || 50;
  const muted = volume === 0;
  return muted ? "Muted" : `Volume ${volume}%`;
}

module.exports = { volumeLabel };

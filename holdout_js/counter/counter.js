class Counter {
  constructor() {
    this.clicks = 0;
  }

  click() {
    this.clicks += 1;
    return this.clicks;
  }
}

module.exports = { Counter };

// 折叠栏目（首页的年份、播客列表）：同一时间只展开一个
const allDetails = document.querySelectorAll("main details");
const HEADER_OFFSET = 110; // 固定页头的高度

allDetails.forEach((detail) => {
  const summary = detail.querySelector("summary");
  let clicked = false; // 只在访客点击时滚动，页面刚打开时不动

  summary.addEventListener("click", () => { clicked = true; });

  detail.addEventListener("toggle", () => {
    if (!detail.open) {
      // 收起时暂停视频，避免看不见了还在出声
      const player = detail.querySelector("iframe");
      if (player) {
        player.contentWindow.postMessage('{"event":"command","func":"pauseVideo","args":""}', "https://www.youtube.com");
      }
      clicked = false;
      return;
    }

    if (!clicked) return;
    clicked = false;

    allDetails.forEach((other) => {
      if (other !== detail) other.open = false;
    });
    setTimeout(() => {
      window.scrollTo(0, summary.getBoundingClientRect().top + window.scrollY - HEADER_OFFSET);
    }, 100);
  });
});

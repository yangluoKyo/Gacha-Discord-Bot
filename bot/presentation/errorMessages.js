const fallback = '系统暂时无法完成操作，请稍后再试。';
const configuration = '当前抽卡系统配置异常，请联系管理员。';

const messages = new Map([
  ['ALREADY_DREW_TODAY', '你今天已经抽过了。'],
  ['PAGE_OUT_OF_RANGE', '这张卡片已不在当前位置，请重新打开背包。'],
  ['CONFIG_ERROR', configuration],
  ['POOL_EMPTY', configuration],
  ['POOL_INVALID', configuration],
  ['CARD_NOT_FOUND', '暂时无法找到这张卡片，请联系管理员。'],
]);

// All other engine and Bot errors, including future codes, share B§9.1's prompt.
export function errorMessage(errorCode) {
  return messages.get(errorCode) ?? fallback;
}

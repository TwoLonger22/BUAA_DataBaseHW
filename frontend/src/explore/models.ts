import type { components } from '../api/generated/schema';
import type { Result } from '../api/client';

export type Work = components['schemas']['ExploreWork'];
export type Spot = components['schemas']['ExploreSpot'];
export type Scene = components['schemas']['ExploreScene'];
export type FeaturedScene = components['schemas']['FeaturedScene'];
export type WorkInfo = Result<'get_work'>;
export type SpotInfo = Result<'get_spot'>;
export type HomeData = Result<'get_explore_home'>;
export type Suggestions = Result<'get_recommendations'>;
export interface PageData<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}
export const typeName: Record<string, string> = {
  ANIME: '动画',
  MOVIE: '电影',
  DRAMA: '剧集',
};
const placeNames: Record<string, string> = {
  須賀神社男坂: '须贺神社男坂',
  須賀神社男坂上: '须贺神社男坂上',
  鎌倉高校前一号踏切: '镰仓高校前一号道口',
  国立新美術館: '国立新美术馆',
  江の島シーキャンドル: '江之岛海之烛',
  明治神宮外苑: '明治神宫外苑',
  千駄ヶ谷駅: '千驮谷站',
  飛騨市図書館: '飞驒市图书馆',
  京都コンサートホール: '京都音乐厅',
};
export const placeName = (name: string) => placeNames[name] || name;
export const prettyCount = (n: number | null | undefined) =>
  n == null ? '—' : n.toLocaleString('zh-CN');

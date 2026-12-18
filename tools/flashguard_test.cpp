// FlashGuard 합성 프레임 시험:  g++ -std=c++17 -I../src flashguard_test.cpp -o fg_test && ./fg_test
#include "FlashGuard.h"
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <functional>
static const int W=320,H=224;
using Gen=std::function<void(std::vector<uint8_t>&,int)>;
static void fill(std::vector<uint8_t>& b,int x0,int y0,int x1,int y1,int v){
  for(int y=y0;y<y1;++y)for(int x=x0;x<x1;++x){uint8_t*p=&b[(y*W+x)*4];p[0]=p[1]=p[2]=v;p[3]=0xff;}}
static void noise(std::vector<uint8_t>& b,int lo,int hi,unsigned seed){ srand(seed);
  for(int y=0;y<H;++y)for(int x=0;x<W;++x){int v=lo+rand()%(hi-lo+1);uint8_t*p=&b[(y*W+x)*4];p[0]=p[1]=p[2]=v;p[3]=0xff;}}
static int fails=0;
static void run(const char*name,int frames,Gen g,std::function<bool(int,float)> expect){
  FlashGuard fg; fg.configure(true); std::vector<uint8_t> b(W*H*4);
  int bad=0; for(int f=0;f<frames;++f){ g(b,f); float gain=fg.process(b.data(),W,H,W*4,true);
    if(!expect(f,gain)){ if(bad<4)printf("   %s: frame %d gain %.2f 예상과 다름\n",name,f,gain); ++bad; } }
  printf("%-40s %s\n",name,bad?"FAIL":"ok"); if(bad)++fails;
}
static void scene(std::vector<uint8_t>&b,int f){ fill(b,0,0,W,H,40); fill(b,(f*3)%250,100,(f*3)%250+40,160,150); }
static void bright(std::vector<uint8_t>&b,int f){ fill(b,0,0,W,H,60+(f%5)*8); fill(b,(f*3)%250,100,(f*3)%250+40,160,200); } // 밝은 격투 스테이지
int main(){
  auto ok1=[](int,float g){return g==1.0f;};
  run("정상 장면은 절대 안 건드림",300,scene,ok1);
  run("[대타격] 1프레임 전체 흰 플래시",120,[](auto&b,int f){ if(f==60) fill(b,0,0,W,H,255); else scene(b,f);},
      [](int f,float g){ return f==60? g<0.3f : g==1.0f; });
  run("[샷건] 2프레임 전체 흰 플래시",120,[](auto&b,int f){ if(f>=60&&f<62) fill(b,0,0,W,H,250); else bright(b,f);},
      [](int f,float g){ return (f>=60&&f<62)? g<0.8f : g==1.0f; });
  run("[스트로브] 흰/검 교대",120,[](auto&b,int f){ if(f>=60&&f<68) fill(b,0,0,W,H,(f%2)?0:255); else scene(b,f);},
      [](int f,float g){ return (f>=60&&f<68&&f%2==0)? g<0.3f : (f<60||f>=68? g==1.0f:true); });
  run("[X] 화면 일부(65%)만 밝음",120,[](auto&b,int f){ scene(b,f); if(f==60) fill(b,0,0,W,int(H*0.65),240);},ok1);
  run("[X] 화면 일부(60%)만 밝음",120,[](auto&b,int f){ scene(b,f); if(f==60) fill(b,0,0,W,int(H*0.60),240);},ok1);
  run("[X] 인트로 TV 노이즈(회색)",200,[](auto&b,int f){ if((f/3)%2) noise(b,90,200,f); else fill(b,0,0,W,H,0);},ok1);
  run("[X] 회색/검정 3프레임 깜빡임",200,[](auto&b,int f){ fill(b,0,0,W,H,((f/3)%2)?170:5);},ok1);
  run("[X] 서서히 흰색으로 페이드",200,[](auto&b,int f){ fill(b,0,0,W,H,std::min(250,20+f*2));},ok1);
  run("[X] 로고 흰 화면(페이드 후 유지)",200,[](auto&b,int f){ fill(b,0,0,W,H,std::min(250,20+f*8)); if(f>40)fill(b,130,90,190,130,30);},ok1);
  run("[장면] 갑자기 흰 장면이 길게 유지",160,[](auto&b,int f){ if(f>=60) fill(b,0,0,W,H,245); else scene(b,f);},
      [](int f,float g){ return f<60? g==1.0f : (f<60+FlashGuard::kHoldMax? g<0.3f : g==1.0f); });
  run("[긴 플래시] 10프레임 전체 흰색",150,[](auto&b,int f){ if(f>=60&&f<70) fill(b,0,0,W,H,252); else scene(b,f);},
      [](int f,float g){ return (f>=60&&f<70)? g<0.5f : g==1.0f; });
  run("[긴 흰 화면] 20프레임은 장면으로 보고 풀어 줌",150,[](auto&b,int f){ if(f>=60&&f<80) fill(b,0,0,W,H,252); else scene(b,f);},
      [](int f,float g){ return (f>=60&&f<60+FlashGuard::kHoldMax)? g<0.5f : g==1.0f || (f>=80); });
  run("[HUD 남는 플래시] 하단 10% 는 그대로",120,[](auto&b,int f){ scene(b,f); if(f>=60&&f<64){ fill(b,0,0,W,int(H*0.9),250);} },
      [](int f,float g){ return (f>=60&&f<64)? g<0.6f : g==1.0f; });
  run("[밝은 스테이지에서 터지는 플래시]",150,[](auto&b,int f){ if(f>=70&&f<74) fill(b,0,0,W,H,255); else bright(b,f);},
      [](int f,float g){ return (f>=70&&f<74)? g<0.7f : g==1.0f; });
  run("[꼬리] 흰색 → 서서히 꺼짐도 같이 어둡게",150,[](auto&b,int f){ if(f>=60&&f<72){ int v=std::max(40,255-(f-60)*20); fill(b,0,0,W,H,v);} else scene(b,f);},
      [](int f,float g){ if(f<60||f>=72) return g==1.0f; if(f==60) return g<0.5f; return true; });
  run("[KOF 타격] 배경만 흰색 + 캐릭터/HUD 유지(80%)",120,[](auto&b,int f){ scene(b,f); if(f==60){ fill(b,0,0,W,int(H*0.80),255);} },
      [](int f,float g){ return f==60? g<0.7f : g==1.0f; });
  run("[X] 6프레임에 걸친 흰색 페이드(장면 전환)",120,[](auto&b,int f){ if(f>=60&&f<66) fill(b,0,0,W,H,40+(f-60)*40); else if(f>=66&&f<80) fill(b,0,0,W,H,250); else scene(b,f);},
      [](int f,float g){ return f<66? g==1.0f : true; });
  { // applyGain 수치 확인
    std::vector<uint8_t> s(8,200),d(8); FlashGuard::applyGain(s.data(),d.data(),2,1,8,true,0.5f);
    bool ok = d[0]==100&&d[1]==100&&d[2]==100&&d[3]==200;
    uint16_t p=(31<<11)|(63<<5)|31,q=0; FlashGuard::applyGain((uint8_t*)&p,(uint8_t*)&q,1,1,2,false,0.5f);
    ok = ok && ((q>>11)&31)==15 && ((q>>5)&63)==31 && (q&31)==15;
    printf("%-40s %s\n","applyGain XRGB/565",ok?"ok":"FAIL"); if(!ok)++fails; }
  { FlashGuard fg; fg.configure(false); std::vector<uint8_t> b(W*H*4); fill(b,0,0,W,H,0); fg.process(b.data(),W,H,W*4,true);
    fill(b,0,0,W,H,255); bool ok=fg.process(b.data(),W,H,W*4,true)==1.0f; printf("%-40s %s\n","OFF 일 때는 아무 것도 안 함",ok?"ok":"FAIL"); if(!ok)++fails; }
  printf(fails?"\n실패 %d\n":"\n전부 통과\n",fails); return fails;
}

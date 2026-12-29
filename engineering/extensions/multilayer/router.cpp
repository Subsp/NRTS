// NRTS multilayer maze router with full-depth plated transitions. The subprocess reads bounded numeric input
// from stdin only. No project names, commands, or file paths enter the solver.
#include <algorithm>
#include <array>
#include <vector>
#include <cmath>
#include <queue>
#include <random>
#include <iostream>
#include <iomanip>
#include <limits>
#include <numeric>
#include <cstdint>
#include <tuple>
#include <iterator>
using namespace std;
constexpr double INF=1e9;
struct Pad {int net; double x,y,w,h,hole; int oval;int launch;double u,v;};
struct Rect {double l,b,r,t;};
struct Trace {int net,layer; double x,y,u,v,w;};
struct Via {int net;double x,y;};
struct Plan {vector<Trace> lines;vector<Via> vias;vector<int> failed;double score=0;};
struct Entry {int f,g,node;bool operator<(const Entry&o)const{
    return f!=o.f?f>o.f:g!=o.g?g<o.g:node>o.node;
}};
struct Net {vector<Pad> pads;double width;int rank;};
double sq(double n){return n*n;}
double cd(double x,double y,double a,double b,double c,double d){
    c-=a;d-=b;x-=a;y-=b;
    double k=clamp((x*c+y*d)/max(1.e-16,c*c+d*d),0.,1.);
    return sqrt(sq(x-k*c)+sq(y-k*d));
}
double rd(double x,double y,double a,double b,double c,double d){
    return sqrt(sq(max({a-x,0.,x-c}))+sq(max({b-y,0.,y-d})));
}
struct Router{
    int W,H,N,nt,limit,seed,L,all;
    int across,diagonal,planeBias,balance;
    vector<int> axis,special,bias,fillCost; vector<double> usage;
    double w,h,s,gap,drill,diam,edge,stroke,planarAllowance,planarStretch;
    int flatTests=0,flatOk=0;
    // These are parameters of the bounded numerical search. No technology defaults.
    double trackMargin,viaMargin,keepViaPad,slowRadius,slowPenalty,largeBusPads,largeBusDelay,fanoutBias,spanBias,tightPad,narrowPad,tinyFirst,narrowFirst,widthPriority,highFanout,fanViaPrice,retryViaPrice,normalViaPrice,turnPrice,sharpMultiplier,viaPrice,segmentPrice,failedPriority,hardFailurePrice,jitterStart,jitterIncrement,heuristicBias,diagonalAllowed,viaAllowed,engineSeed;
    vector<Net> nets;vector<Pad> pads;vector<Rect> block;
    vector<unsigned char> wall,novia,slow,target;
    vector<int> dist,parent,changed,tree;vector<signed char> dir;
    vector<int> boost;vector<double> order;
    long long expansions=0;
    mt19937 randgen;
    int xof(int a)const{return a%W;}
    int yof(int a)const{return a%N/W;}
    int id(double x,double y)const{return int(round(x/s))+int(round(y/s))*W;}
    int layer(int i)const{return i/N;}
    static int bound(double n,int hi){return clamp(int(n),0,hi-1);}
    void init(){
        int np,nr;
        if(!(cin>>w>>h>>s>>gap>>diam>>drill>>edge>>seed>>limit>>nt>>np>>nr))throw 0;
        // Size limits protect the solver process. Fabrication limits live in the model.
        if(!(w>0&&h>0&&s>0&&w/s<100000&&h/s<100000&&nt>0&&nt<4096&&np<8192&&np>=2&&
             nr<4096&&nr>=0&&limit>0&&limit<=256&&gap>=0&&diam>drill&&drill>0&&edge>=s))throw 0;
        int protocol=0;
        if(!(cin>>protocol>>trackMargin>>viaMargin>>keepViaPad>>slowRadius>>slowPenalty>>largeBusPads>>largeBusDelay>>fanoutBias>>spanBias>>tightPad>>narrowPad>>tinyFirst>>narrowFirst>>widthPriority>>highFanout>>fanViaPrice>>retryViaPrice>>normalViaPrice>>turnPrice>>sharpMultiplier>>viaPrice>>segmentPrice>>failedPriority>>hardFailurePrice>>jitterStart>>jitterIncrement>>heuristicBias>>diagonalAllowed>>viaAllowed>>engineSeed>>planarAllowance>>planarStretch) || protocol!=5)throw 0;
        if(!(planarAllowance>=0 && planarAllowance<=max(w,h)*2 && planarStretch>=0 && planarStretch<=4 && heuristicBias>=1 && trackMargin>=0 && viaMargin>=0 && engineSeed>=0 && engineSeed<=100000000 &&
             slowPenalty>=0&&slowPenalty<=255&&max({fanViaPrice,retryViaPrice,normalViaPrice,turnPrice})/s<1e5))throw 0;
        if((w/s+1)*(h/s+1)>3200000)throw 0;
        W=int(floor(w/s+.0001))+1;H=int(floor(h/s+.0001))+1;N=W*H;
        if(N>3100000||N<1)throw 0;
        if(!(cin>>L>>across>>diagonal>>planeBias>>balance)||L<2||L>12||L%2||int64_t(L)*N>13200000||
           min({across,diagonal,planeBias,balance})<0||max({across,diagonal,planeBias,balance})>5000)throw 0;
        all=(1<<L)-1;
        axis.resize(L);special.resize(L);bias.resize(L);fillCost.resize(L);usage.resize(L);
        for(int j=0;j<L;j++){
            if(!(cin>>axis[j]>>special[j]>>bias[j])||axis[j]<0||axis[j]>2||
               special[j]< -1||special[j]>=nt||bias[j]<0||bias[j]>5000)throw 0;
            if((j==0||j==L-1)&&special[j]>=0)throw 0;
        }
        randgen.seed(seed+int(engineSeed));
        nets.resize(nt);
        for(Net& n:nets){cin>>n.width;if(!(n.width>0&&n.width<=min(w,h)))throw 0;}
        for(int j=0;j<np;++j){
            Pad p;cin>>p.net>>p.x>>p.y>>p.w>>p.h>>p.hole>>p.oval>>p.launch>>p.u>>p.v;
            if(!cin||p.net>=nt||p.net< -1||!(p.x>=0&&p.x<=w&&p.y>=0&&p.y<=h&&p.w>0&&p.h>0))throw 0;
            if(p.launch && (!(p.u>=0&&p.u<=w&&p.v>=0&&p.v<=h) || p.net<0 || p.launch<1 || p.launch>2 || p.hole>0))throw 0;
            pads.push_back(p);
            if(p.launch){p.x=p.u;p.y=p.v;p.w=diam;p.h=diam;p.hole=drill;p.oval=1;}
            if(p.net>=0)nets[p.net].pads.push_back(p);
        }
        for(int j=0;j<nr;++j){Rect r;cin>>r.l>>r.b>>r.r>>r.t;if(!cin)throw 0;block.push_back(r);}
        wall.resize(L*N);novia.resize(N);slow.resize(L*N);target.resize(L*N);
        dist.assign(L*N,1000000000);parent.resize(L*N);dir.resize(L*N);
        order.resize(nt);boost.resize(nt);
        for(int a=0;a<nt;++a){
            auto& v=nets[a].pads;if(v.size()<2)throw 0;
            double span=0,tiny=INF;
            for(auto &p:v){
                tiny=min(tiny,min(p.w,p.h));
                for(auto&q:v)span=max(span,hypot(p.x-q.x,p.y-q.y));
            }
            order[a]=(v.size()>largeBusPads?largeBusDelay:0)+(v.size()-2)*fanoutBias+span*spanBias+
                     (tiny<tightPad?-tinyFirst:tiny<narrowPad?-narrowFirst:0)-nets[a].width*widthPriority;
        }
    }
    template<class F> void paint(double a,double b,double c,double d,int layers,double outer,double inner,F distance){
        const double pad=max(outer+stroke/2+trackMargin+slowRadius,inner+diam/2+viaMargin)+s;
        int l=bound(floor((a-pad)/s),W),r=bound(ceil((c+pad)/s),W);
        int bt=bound(floor((b-pad)/s),H),tp=bound(ceil((d+pad)/s),H);
        const double clear=outer+stroke/2+trackMargin;
        const double via=inner+diam/2+viaMargin;
        for(int j=bt;j<=tp;j++)for(int i=l;i<=r;i++){
            const int pos=j*W+i;double delta=distance(i*s,j*s);
            if(delta<via)novia[pos]=1;
            if(layers && delta<clear+slowRadius){
                unsigned mask=unsigned(layers);
                while(mask){
                    int z=__builtin_ctz(mask);mask&=mask-1;
                    if(delta<clear)wall[pos+z*N]=1;
                    else slow[pos+z*N]=int(slowPenalty);
                }
            }
        }
    }
    struct PaintCache {
        size_t lines=0,vias=0;
        double stroke=0;
        vector<unsigned char> wall,slow,novia;
    };
    vector<PaintCache> caches;
    // The successful part of each pass is append-only. Per-width snapshots only
    // contain accepted traces and barrels, never rejected attempts or search state.
    void fixedObstacles(){
        fill(wall.begin(),wall.end(),0);fill(novia.begin(),novia.end(),0);fill(slow.begin(),slow.end(),0);
        const double limit=edge+stroke/2,vm=edge+diam/2;
        for(int j=0;j<H;j++){
            const double ly=min(j*s,h-j*s);
            for(int i=0;i<W;i++){
                double v=min({i*s,w-i*s,ly});int z=j*W+i;
                if(v<limit)for(int k=0;k<L;++k)wall[z+k*N]=1;
                if(v<vm)novia[z]=1;
            }
        }
        for(auto&q:block)paint(q.l,q.b,q.r,q.t,all,gap,gap,[&](double x,double y){
            return rd(x,y,q.l,q.b,q.r,q.t);});
    }
    void growObstacles(const Plan&layout,size_t start,size_t vstart){
        for(size_t j=start;j<layout.lines.size();++j){
            auto&t=layout.lines[j];
            auto paintSegment=[&](double l,double b,double r,double v){
                paint(min(l,r),min(b,v),max(l,r),max(b,v),1<<t.layer,gap+t.w/2,gap+t.w/2,
                      [&](double x,double y){return cd(x,y,l,b,r,v);});
            };
            int pieces=1+int(max(abs(t.u-t.x),abs(t.v-t.y))/1.6);
            for(int k=0;k<pieces;k++){
                auto dx=(t.u-t.x)/pieces,dy=(t.v-t.y)/pieces;
                paintSegment(t.x+dx*k,t.y+dy*k,t.x+dx*(k+1),t.y+dy*(k+1));
            }
        }
        for(size_t j=vstart;j<layout.vias.size();++j){
            auto &v=layout.vias[j];
            paint(v.x,v.y,v.x,v.y,all,gap+diam/2,gap+diam/2,[&](double x,double y){return hypot(x-v.x,y-v.y);});
        }
    }
    void build(int a,const Plan &layout){
        stroke=nets[a].width;
        auto cache=find_if(caches.begin(),caches.end(),[&](auto&i){return i.stroke==stroke;});
        if(cache==caches.end()&&caches.size()<3 && (caches.size()+1)*size_t(2*L+1)*N<=90000000){
            caches.emplace_back();
            cache=prev(caches.end());cache->stroke=stroke;
        }
        if(cache==caches.end()||cache->wall.empty())fixedObstacles();
        else{
            wall.swap(cache->wall);novia.swap(cache->novia);slow.swap(cache->slow);
        }
        if(cache==caches.end())growObstacles(layout,0,0);
        else{
            growObstacles(layout,cache->lines,cache->vias);
            cache->lines=layout.lines.size();cache->vias=layout.vias.size();
            cache->wall=wall;cache->slow=slow;cache->novia=novia;
        }
        // Reference layers are net-specific. A through barrel may pass with relief.
        bool isPlane=find(special.begin(),special.end(),a)!=special.end();
        fill(usage.begin(),usage.end(),0.);
        for(auto &t:layout.lines)usage[t.layer]+=hypot(t.u-t.x,t.v-t.y);
        double peak=*max_element(usage.begin(),usage.end());
        for(int k=0;k<L;k++){
            if(special[k]>=0 && special[k]!=a)fill(wall.begin()+k*N,wall.begin()+(k+1)*N,1);
            fillCost[k]=bias[k]+(isPlane && special[k]!=a?planeBias:0)+(peak>0?int(round(usage[k]/peak*balance)):0);
        }
        for(auto&p:pads){
            double l=p.x-p.w/2,b=p.y-p.h/2,r=p.x+p.w/2,t=p.y+p.h/2;
            double radius=p.oval?min(p.w,p.h)/2:0.;
            paint(l,b,r,t,p.net==a?0:(p.hole?all:1),gap,max(gap,keepViaPad),[&](double x,double y){
                return rd(x,y,l+radius,b+radius,r-radius,t-radius)-radius;});
            if(p.launch){
                // Off-grid breakout pads, leads and barrels reserve every affected grid cell.
                double sep=gap+nets[p.net].width/2;
                paint(min(p.x,p.u),min(p.y,p.v),max(p.x,p.u),max(p.y,p.v),
                    p.net==a?0:1,sep,sep,[&](double x,double y){return cd(x,y,p.x,p.y,p.u,p.v);});
                paint(p.u,p.v,p.u,p.v,p.net==a?0:all,gap+diam/2,gap+diam/2,
                    [&](double x,double y){return hypot(x-p.u,y-p.v);});
            }
        }
    }
    void addtree(int i){
        if(!target[i]){target[i]=1;tree.push_back(i);}
    }
    vector<int> pnodes(const Pad&p){
        int c=id(p.x,p.y);vector<int> v;
        if(p.launch!=2&&!wall[c])v.push_back(c);
        if(p.hole)for(int k=1;k<L;k++)if(!wall[c+k*N])v.push_back(c+k*N);
        return v;
    }
    void clearTree(){
        for(int i:tree)target[i]=0;
        tree.clear();
    }
    vector<int> maze(const Pad&p,int pass,bool high,bool flat=false){
        // The heuristic is the minimum 45-degree distance to the tree bounding box.
        // The distance weight and extra budget for a planar trial come from the selected model.
        int xmin=W,xmax=0,ymin=H,ymax=0;
        for(int i:tree){xmin=min(xmin,xof(i));xmax=max(xmax,xof(i));ymin=min(ymin,yof(i));ymax=max(ymax,yof(i));}
        int vr=int((high?fanViaPrice:(pass%3==2?retryViaPrice:normalViaPrice))*100/s);
        int corner=int(turnPrice*100/s);
        int ceiling=1000000000;
        if(flat){
            const int xp=id(p.x,p.y),x=xof(xp),y=yof(xp);
            int dx=max({0,xmin-x,x-xmax}),dy=max({0,ymin-y,y-ymax});
            double octile=100*max(dx,dy)+41*min(dx,dy);
            ceiling=int(ceil(octile*(1.0+planarStretch)+planarAllowance*100/s));
        }
        priority_queue<Entry> queue;
        const int offsetX[8]={1,1,0,-1,-1,-1,0,1},offsetY[8]={0,1,1,1,0,-1,-1,-1};
        vector<array<int,8>> baseCost(L);
        for(int z=0;z<L;++z)for(int k=0;k<8;++k){
            const int angleCost=(!axis[z]?0:((k&1)?diagonal:((k&2)?axis[z]==1:axis[z]==2)?across:0));
            baseCost[z][k]=((k&1)?141:100)+angleCost+fillCost[z];
        }
        auto push=[&](int i,int g,int from,int direction,int x,int y){
            if(g>=dist[i])return;
            int dx=max({0,xmin-x,x-xmax}),dy=max({0,ymin-y,y-ymax});
            int h1=100*max(dx,dy)+41*min(dx,dy);
            if(g+h1>ceiling)return;
            if(dist[i]==1000000000)changed.push_back(i);
            dist[i]=g;parent[i]=from;dir[i]=direction;
            queue.push({g+h1+(high?0:h1/int(heuristicBias)),g,i});
        };
        for(int u:pnodes(p))push(u,0,-1,-1,xof(u),yof(u));
        int move[8]={1,1+W,W,W-1,-1,-W-1,-W,1-W};
        vector<int> path;
        while(!queue.empty()){
            Entry cur=queue.top();queue.pop();
            int i=cur.node;
            if(cur.g!=dist[i])continue;
            if(target[i]){
                while(i!=-1){path.push_back(i);i=parent[i];}
                break;
            }
            ++expansions;
            if(expansions>int64_t(L)*16000000LL)throw 1;
            const int z=layer(i),q=i-z*N,y=q/W,x=q-y*W;
            // fixedObstacles always blocks the complete outer row/column.
            if(x<=0||x>=W-1||y<=0||y>=H-1)throw 0;
            for(int k=0;k<8;++k){
                if(!diagonalAllowed && (k&1))continue;
                int v=i+move[k];

                if(wall[v])continue;
                int turn=dir[i]<0?0:abs(dir[i]-k);
                int change=min(turn,8-turn);
                int g=cur.g+baseCost[z][k]+(change>0?corner*(change==1?1:int(sharpMultiplier)):0)+slow[v];
                if(dist[v]>g)push(v,g,i,k,x+offsetX[k],y+offsetY[k]);
            }
            if(!flat && viaAllowed && !novia[q]){
                // One normal via is a single all-layer barrel, never a blind layer step.
                for(int k=0;k<L;k++){
                    int v=q+k*N;
                    if(k!=z && !wall[v]&&dist[v]>cur.g+vr)push(v,cur.g+vr,i,-1,x,y);
                }
            }
        }
        for(int i:changed)dist[i]=1000000000;
        changed.clear();
        return path;
    }
    void commit(int a,vector<int>&seq,Plan &layout){
        for(int i:seq)addtree(i);
        size_t i=1;
        while(i<seq.size()){
            int from=seq[i-1],delta=seq[i]-from;
            if(layer(seq[i])!=layer(from)){
                if(seq[i]%N!=from%N)throw 0;
                for(int k=0;k<L;k++)if(!wall[from%N+k*N])addtree(from%N+k*N);
                double x=xof(from)*s,y=yof(from)*s;
                layout.vias.push_back({a,x,y});layout.score+=viaPrice;
                paint(x,y,x,y,0,gap+diam/2,gap+diam/2,[&](double xx,double yy){return hypot(xx-x,yy-y);});
            }else{
                while(i+1<seq.size()&&seq[i+1]-seq[i]==delta)++i;
                int to=seq[i];
                double x=xof(from)*s,y=yof(from)*s,u=xof(to)*s,v=yof(to)*s;
                layout.lines.push_back({a,layer(from),x,y,u,v,stroke});
                layout.score+=hypot(x-u,y-v)+segmentPrice;
            }
            ++i;
        }
    }
    bool route(int a,Plan&lay,int pass){
        clearTree();build(a,lay);
        auto todo=nets[a].pads;
        if(pass>0)shuffle(todo.begin(),todo.end(),randgen);
        if(pass==0)sort(todo.begin(),todo.end(),[](const Pad&a,const Pad&b){return min(a.w,a.h)<min(b.w,b.h);});
        for(int k:pnodes(todo.front()))addtree(k);
        if(tree.empty())return false;
        todo.erase(todo.begin());
        while(!todo.empty()){
            int q=-1;double shortest=INF;
            for(int j=0;j<int(todo.size());++j){
                auto& p=todo[j];
                for(int i:tree){
                    double length=sq(xof(i)*s-p.x)+sq(yof(i)*s-p.y);
                    if(length<shortest){shortest=length;q=j;}
                }
            }
            Pad p=todo[q];todo.erase(todo.begin()+q);
            vector<int> seq;
            // A pair of plated pins has a start and a target on every available
            // plane. Try a bounded path on any one foil before adding barrels.
            if(planarAllowance>0 && nets[a].pads.size()==2 && p.hole &&
               nets[a].pads[0].hole && nets[a].pads[1].hole){
                ++flatTests;
                seq=maze(p,pass,false,true);
                if(!seq.empty())++flatOk;
            }
            if(seq.empty())seq=maze(p,pass,nets[a].pads.size()>highFanout);
            if(seq.empty())return false;
            commit(a,seq,lay);
            for(int k:pnodes(p))addtree(k);
        }
        return true;
    }
    void run(){
        Plan best;best.score=INF;int rounds=0;int firstErrors=-1;bool truncated=false;
        for(int j=0;j<limit;++j){
            ++rounds;caches.clear();
            vector<pair<double,int>> priority;
            for(int i=0;i<nt;i++){
                double jitter=j?((randgen()%10000)/10000.-.5)*(jitterStart+j*jitterIncrement):0;
                priority.push_back({order[i]-boost[i]*failedPriority+jitter,i});
            }
            sort(priority.begin(),priority.end());
            Plan lay;
            try{ for(auto pair:priority){
                int a=pair.second;
                auto q=lay.lines.size(),v=lay.vias.size();double old=lay.score;
                if(!route(a,lay,j)){
                    lay.lines.resize(q);lay.vias.resize(v);lay.score=old;
                    lay.failed.push_back(a);++boost[a];
                }
            }}catch(int cause){
                if(cause!=1 || j==0)throw;
                --rounds;truncated=true;break;
            }
            lay.score+=lay.failed.size()*hardFailurePrice;
            if(!j)firstErrors=int(lay.failed.size());
            if(rounds==1||lay.failed.size()<best.failed.size()||
               (lay.failed.size()==best.failed.size()&&lay.score<best.score))best=lay;
            if(lay.failed.empty())break;
        }
        cout<<fixed<<setprecision(6);
        cout<<"S "<<rounds<<" "<<firstErrors<<" "<<expansions<<" "<<flatTests<<" "<<flatOk<<" "<<truncated<<"\n";
        for(int n:best.failed)cout<<"F "<<n<<"\n";
        for(auto&t:best.lines)cout<<"T "<<t.net<<" "<<t.layer+1<<" "<<t.x<<" "<<t.y<<" "<<t.u<<" "<<t.v<<" "<<t.w<<"\n";
        for(auto&v:best.vias)cout<<"V "<<v.net<<" "<<v.x<<" "<<v.y<<" "<<diam<<" "<<drill<<"\n";
        cout<<"END\n";
    }
};
int main(){
    ios::sync_with_stdio(false);
    try{Router r;r.init();r.run();return 0;}catch(int i){return 2+i;}catch(...){return 5;}
}

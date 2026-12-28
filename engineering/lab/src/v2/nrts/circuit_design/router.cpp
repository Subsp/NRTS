// NRTS two-copper-layer maze router. The subprocess reads bounded numeric input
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
#include <tuple>
using namespace std;
constexpr double INF=1e9;
struct Pad {int net; double x,y,w,h,hole; int oval;};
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
    int W,H,N,nt,limit,seed;
    double w,h,s,gap,drill,diam,edge,stroke;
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
        if(!(w>=10&&h>=10&&s>=.05&&s<=.3&&w<=150&&h<=150&&nt>0&&nt<=220&&np<=440&&np>=2&&nr<=12&&nr>=0&&limit>0&&limit<=32&&gap>=.16&&gap<=.65))throw 0;
        W=int(floor(w/s+.0001))+1;H=int(floor(h/s+.0001))+1;N=W*H;
        if(N>3100000||N<1)throw 0;
        randgen.seed(seed+55017);
        nets.resize(nt);
        for(Net& n:nets){cin>>n.width;if(!(n.width>=.16&&n.width<=.8))throw 0;}
        for(int j=0;j<np;++j){
            Pad p;cin>>p.net>>p.x>>p.y>>p.w>>p.h>>p.hole>>p.oval;
            if(!cin||p.net>=nt||p.net< -1||!(p.x>=0&&p.x<=w&&p.y>=0&&p.y<=h&&p.w>0&&p.h>0))throw 0;
            pads.push_back(p);if(p.net>=0)nets[p.net].pads.push_back(p);
        }
        for(int j=0;j<nr;++j){Rect r;cin>>r.l>>r.b>>r.r>>r.t;if(!cin)throw 0;block.push_back(r);}
        wall.resize(2*N);novia.resize(N);slow.resize(2*N);target.resize(2*N);
        dist.assign(2*N,1000000000);parent.resize(2*N);dir.resize(2*N);
        order.resize(nt);boost.resize(nt);
        for(int a=0;a<nt;++a){
            auto& v=nets[a].pads;if(v.size()<2)throw 0;
            double span=0,tiny=10;
            for(auto &p:v){
                tiny=min(tiny,min(p.w,p.h));
                for(auto&q:v)span=max(span,hypot(p.x-q.x,p.y-q.y));
            }
            order[a]=(v.size()>7?110:0)+(v.size()-2)*2.4+span*.23+
                     (tiny<.45?-19:tiny<.72?-6:0)-nets[a].width*4;
        }
    }
    template<class F> void paint(double a,double b,double c,double d,int layers,double outer,double inner,F distance){
        const double pad=outer+max({stroke/2+.22,diam/2+.12,.5});
        int l=bound(floor((a-pad)/s),W),r=bound(ceil((c+pad)/s),W);
        int bt=bound(floor((b-pad)/s),H),tp=bound(ceil((d+pad)/s),H);
        const double clear=outer+stroke/2+.012;
        const double via=inner+diam/2+.013;
        for(int j=bt;j<=tp;j++)for(int i=l;i<=r;i++){
            const int pos=j*W+i;double delta=distance(i*s,j*s);
            if(delta<via)novia[pos]=1;
            if(delta<clear){
                if(layers&1)wall[pos]=1;
                if(layers&2)wall[pos+N]=1;
            }else if(delta<clear+.14){
                if(layers&1)slow[pos]=5;
                if(layers&2)slow[pos+N]=5;
            }
        }
    }
    void build(int a,const Plan &layout){
        stroke=nets[a].width;
        fill(wall.begin(),wall.end(),0);fill(novia.begin(),novia.end(),0);fill(slow.begin(),slow.end(),0);
        const double limit=edge+stroke/2,vm=edge+diam/2;
        for(int j=0;j<H;j++){
            const double ly=min(j*s,h-j*s);
            for(int i=0;i<W;i++){
                double v=min({i*s,w-i*s,ly});int z=j*W+i;
                if(v<limit)wall[z]=wall[z+N]=1;
                if(v<vm)novia[z]=1;
            }
        }
        for(auto&q:block)paint(q.l,q.b,q.r,q.t,3,gap,gap,[&](double x,double y){
            return rd(x,y,q.l,q.b,q.r,q.t);});
        for(auto&p:pads){
            double l=p.x-p.w/2,b=p.y-p.h/2,r=p.x+p.w/2,t=p.y+p.h/2;
            double radius=p.oval?min(p.w,p.h)/2:0.;
            paint(l,b,r,t,p.net==a?0:(p.hole?3:1),gap,max(gap,.20),[&](double x,double y){
                return rd(x,y,l+radius,b+radius,r-radius,t-radius)-radius;});
        }
        for(auto&t:layout.lines){
            if(t.net==a)continue;
            auto paintSegment=[&](double l,double b,double r,double v){
                paint(min(l,r),min(b,v),max(l,r),max(b,v),1<<t.layer,gap+t.w/2,gap+t.w/2,
                      [&](double x,double y){return cd(x,y,l,b,r,v);});
            };
            // Bounded tiles ensure O(length) marking for diagonals as well.
            int pieces=1+int(max(abs(t.u-t.x),abs(t.v-t.y))/1.6);
            for(int k=0;k<pieces;k++){
                auto dx=(t.u-t.x)/pieces,dy=(t.v-t.y)/pieces;
                paintSegment(t.x+dx*k,t.y+dy*k,t.x+dx*(k+1),t.y+dy*(k+1));
            }
        }
        for(auto&v:layout.vias)
            paint(v.x,v.y,v.x,v.y,3,gap+diam/2,gap+diam/2,[&](double x,double y){return hypot(x-v.x,y-v.y);});
    }
    void addtree(int i){
        if(!target[i]){target[i]=1;tree.push_back(i);}
    }
    vector<int> pnodes(const Pad&p){
        int c=id(p.x,p.y);vector<int> v;
        if(!wall[c])v.push_back(c);
        if(p.hole&&!wall[c+N])v.push_back(c+N);
        return v;
    }
    void clearTree(){
        for(int i:tree)target[i]=0;
        tree.clear();
    }
    vector<int> maze(const Pad&p,int pass,bool high){
        // The heuristic is the minimum 45-degree distance to the tree bounding box.
        // Multiplicative weight is near 1, only a small bias for estimated distance.
        int xmin=W,xmax=0,ymin=H,ymax=0;
        for(int i:tree){xmin=min(xmin,xof(i));xmax=max(xmax,xof(i));ymin=min(ymin,yof(i));ymax=max(ymax,yof(i));}
        int vr=int((high?3.1:(pass%3==2?3.4:5.2))*100/s);
        int corner=int(.30*100/s);
        priority_queue<Entry> queue;
        auto push=[&](int i,int g,int from,int direction){
            if(g>=dist[i])return;
            if(dist[i]==1000000000)changed.push_back(i);
            dist[i]=g;parent[i]=from;dir[i]=direction;
            int x=xof(i),y=yof(i);
            int dx=max({0,xmin-x,x-xmax}),dy=max({0,ymin-y,y-ymax});
            int h1=100*max(dx,dy)+41*min(dx,dy);
            queue.push({g+h1+(high?0:h1/24),g,i});
        };
        for(int u:pnodes(p))push(u,0,-1,-1);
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
            if(expansions>24000000LL)throw 1;
            for(int k=0;k<8;++k){
                int v=i+move[k];
                if(wall[v])continue;
                int turn=dir[i]<0?0:abs(dir[i]-k);
                int change=min(turn,8-turn);
                int g=cur.g+((k&1)?141:100)+(change>0?corner*(change==1?1:4):0)+slow[v];
                if(dist[v]>g)push(v,g,i,k);
            }
            if(!novia[i%N]){
                int v=i<N?i+N:i-N;
                if(!wall[v]&&dist[v]>cur.g+vr)push(v,cur.g+vr,i,-1);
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
            if(abs(delta)==N){
                double x=xof(from)*s,y=yof(from)*s;
                layout.vias.push_back({a,x,y});layout.score+=5;
                paint(x,y,x,y,0,gap+diam/2,gap+diam/2,[&](double xx,double yy){return hypot(xx-x,yy-y);});
            }else{
                while(i+1<seq.size()&&seq[i+1]-seq[i]==delta)++i;
                int to=seq[i];
                double x=xof(from)*s,y=yof(from)*s,u=xof(to)*s,v=yof(to)*s;
                layout.lines.push_back({a,layer(from),x,y,u,v,stroke});
                layout.score+=hypot(x-u,y-v)+.18;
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
            vector<int> seq=maze(p,pass,nets[a].pads.size()>9);
            if(seq.empty())return false;
            commit(a,seq,lay);
            for(int k:pnodes(p))addtree(k);
        }
        return true;
    }
    void run(){
        Plan best;best.score=INF;int rounds=0;int firstErrors=-1;
        for(int j=0;j<limit;++j){
            ++rounds;
            vector<pair<double,int>> priority;
            for(int i=0;i<nt;i++){
                double jitter=j?((randgen()%10000)/10000.-.5)*(10+j*3):0;
                priority.push_back({order[i]-boost[i]*44+jitter,i});
            }
            sort(priority.begin(),priority.end());
            Plan lay;
            for(auto pair:priority){
                int a=pair.second;
                auto q=lay.lines.size(),v=lay.vias.size();double old=lay.score;
                if(!route(a,lay,j)){
                    lay.lines.resize(q);lay.vias.resize(v);lay.score=old;
                    lay.failed.push_back(a);++boost[a];
                }
            }
            lay.score+=lay.failed.size()*100000;
            if(!j)firstErrors=int(lay.failed.size());
            if(lay.score<best.score)best=lay;
            if(lay.failed.empty())break;
        }
        cout<<fixed<<setprecision(6);
        cout<<"S "<<rounds<<" "<<firstErrors<<" "<<expansions<<"\n";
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

// Single-panel adapter for the two Codim-IPC material headers. Serial traversal
// keeps the elements in TRP order. The rail has one shared unknown throughout.
#include <Eigen/Dense>
#include <Eigen/Sparse>
#include <cmath>
#include <tuple>
#include <map>
#include <vector>
#include <stdexcept>
#include <limits>
#include <algorithm>
#include <string>
#include "UTILS.h"
#include "DIHEDRAL_ANGLE.h"

#if defined(ORTHO_STVK) || defined(C1SL)
#error Unexpected Codim-IPC energy variant
#endif
#define TIMER_FLAG(name)
namespace JGSL {
template<class T,int d> using VECTOR = Eigen::Matrix<T,d,1>;
template<class T,int d> using MATRIX = Eigen::Matrix<T,d,d>;
template<class T> struct CSR_MATRIX; // referenced by unused upstream test templates
template<class T,int d> struct VECTOR_STORAGE;
template<class T> struct FIELDS { enum {x0=0, g=1, IB=0}; };

template<class... Types> struct Columns {
    using Row = std::tuple<Types...>;
    std::vector<Row> rows;
    int size;
    explicit Columns(int n): rows(n),size(n) {}
    Row& Get_Unchecked(int i) { return rows[i]; }
    template<class Fn> void Each(Fn f) {
        for(int i=0;i<size;i++) f(i,rows[i]);
    }
    template<class Fn> void Par_Each(Fn f) { Each(f); }
    template<class Other> struct Joined {
        Columns& left;
        Other& right;
        template<class Fn> void Each(Fn f) {
            for(int i=0;i<left.size;i++)
                f(i,std::tuple_cat(left.rows[i],right.rows[i]));
        }
        template<class Fn> void Par_Each(Fn f) { Each(f); }
    };
    template<class Other> Joined<Other> Join(Other& rhs) { return {*this,rhs}; }
};
template<int d> using MESH_ELEM = Columns<VECTOR<int,d+1>>;
template<class T,int d> using MESH_NODE = Columns<VECTOR<T,d>>;
template<class T,int d> using MESH_NODE_ATTR = Columns<VECTOR<T,d>,VECTOR<T,d>>;
template<class T,int d> using MESH_ELEM_ATTR = Columns<MATRIX<T,d>,MATRIX<T,d>>;
template<class T,int d> using FIXED_COROTATED = Columns<MATRIX<T,d>,T,T,T>;
}
#include <FEM/Shell/INEXT.h>
#include <FEM/Shell/ANISO_INEXT.h>

using namespace JGSL;
using namespace Eigen;
using Entries = std::vector<Triplet<double>>;
using PanelMatrix = SparseMatrix<double>;

struct Panel {
    MESH_NODE<double,3> x;
    MESH_NODE_ATTR<double,3> node;
    MESH_ELEM<2> tri;
    MESH_ELEM_ATTR<double,2> metric;
    FIXED_COROTATED<double,2> material;
    std::vector<bool> pinned;
    Vector2d limit{1.10,0}, onset{1.08,0}, stiffness{.001,0};
    Vector4d elastic{1.887,0,9.67,.70};
    Vector3d bounds;
    bool principal;
    VectorXi dof;
    VectorXd mass;
    struct Hinge { Vector4i ids; double k; };
    std::vector<Hinge> hinges;
    int dim=1;

    Vector3d& pos(int i) { return std::get<0>(x.rows[i]); }
    Vector3d& rest(int i) { return std::get<0>(node.rows[i]); }
    Vector3d& grad(int i) { return std::get<1>(node.rows[i]); }

    Panel(int n,int m,const double* uv,const int* faces,const double* weights,
          const int* flags,bool iso,double shear):
        x(n),node(n),tri(m),metric(m),material(m),pinned(n),
        bounds(shear>0 ? Vector3d(.105,.105,shear) : Vector3d::Constant(2)),
        principal(iso),dof(VectorXi::Constant(3*n,-1)),mass(3*n) {
        // 1 = pin, 2 = shared rail, 3 = held rail, 4 = planar interior.
        if(std::find(flags,flags+n,3)!=flags+n) dim=0;
        for(int i=0;i<n;i++) {
            rest(i) << uv[2*i],0,uv[2*i+1];
            mass.segment<3>(3*i).setConstant(weights[i]);
            pinned[i]=flags[i]==1 || flags[i]==3;
            if(flags[i]==2) { dof[3*i]=0; rail=3*i; }
            if(flags[i]==4) { dof[3*i]=dim++; dof[3*i+2]=dim++; }
            if(flags[i]==0) for(int j=0;j<3;j++) dof[3*i+j]=dim++;
        }
        std::map<std::pair<int,int>,std::pair<int,double>> edges;
        for(int i=0;i<m;i++) {
            Vector3i t=Map<const Vector3i>(faces+3*i);
            if(pinned[t[0]] && pinned[t[1]] && pinned[t[2]])
                throw std::runtime_error("fixed face would be skipped");
            tri.rows[i]={t};
            Matrix<double,3,2> B;
            B << rest(t[1])-rest(t[0]),rest(t[2])-rest(t[0]);
            double area=.5*B.col(0).cross(B.col(1)).norm();
            metric.rows[i]={B.transpose()*B,Matrix2d::Zero()};
            material.rows[i]={Matrix2d::Identity(),area,0.,0.};
            for(int j=0;j<3;j++) {
                int a=t[j], b=t[(j+1)%3], c=t[(j+2)%3];
                auto it=edges.find({b,a});
                if(it==edges.end()) edges[{a,b}]={c,area};
                else {
                    auto [opp,other]=it->second;
                    double ratio=1.5*(rest(a)-rest(b)).squaredNorm()/(area+other);
                    hinges.push_back({{c,a,b,opp},1e-6*ratio});
                }
            }
        }
    }

    // Potential in joules. Time scaling is applied to inertia instead.
    double evaluate(const VectorXd& q, VectorXd* g=nullptr, Entries* H=nullptr,
                    bool project=false) {
        for(int i=0;i<x.size;i++) pos(i)=q.segment<3>(3*i);
        double e=0;
        if(principal && !Compute_Inextensibility_Energy(tri,1.,limit,onset,stiffness,
                    pinned,x,node,metric,material,e)) return INFINITY;
        if(!Check_Fiber_Feasibility(tri,1.,bounds,pinned,x,node,metric,material))
            return INFINITY;
        Compute_Fiber_Energy(tri,1.,elastic,bounds,pinned,x,node,metric,material,e);
        if(g) {
            for(int i=0;i<x.size;i++) grad(i).setZero();
            if(principal) Compute_Inextensibility_Gradient(tri,1.,limit,onset,stiffness,
                        pinned,x,node,metric,material);
            Compute_Fiber_Gradient(tri,1.,elastic,bounds,pinned,x,node,metric,material);
        }
        if(H) {
            if(principal) Compute_Inextensibility_Hessian(tri,1.,project,limit,onset,stiffness,
                        pinned,x,node,metric,material,*H);
            Compute_Fiber_Hessian(tri,1.,project,elastic,bounds,pinned,x,node,metric,material,*H);
        }
        for(auto& [t,k]:hinges) {
            double angle;
            Compute_Dihedral_Angle(pos(t[0]),pos(t[1]),pos(t[2]),pos(t[3]),angle);
            e+=k*angle*angle;
            if(!g) continue;
            Matrix<double,12,1> v;
            Compute_Dihedral_Angle_Gradient(pos(t[0]),pos(t[1]),pos(t[2]),pos(t[3]),v);
            for(int i=0;i<4;i++) grad(t[i])+=2*k*angle*v.segment<3>(3*i);
            // Gauss-Newton for the bending term only.
            if(H) for(int i=0;i<12;i++) for(int j=0;j<12;j++)
                H->emplace_back(3*t[i/3]+i%3,3*t[j/3]+j%3,2*k*v[i]*v[j]);
        }
        if(g) for(int i=0;i<x.size;i++) g->segment<3>(3*i)=grad(i);
        return e;
    }

    VectorXd reduce(const VectorXd& g) const {
        VectorXd r=VectorXd::Zero(dim);
        for(int i=0;i<dof.size();i++) if(dof[i]>=0) r[dof[i]]+=g[i];
        return r;
    }
    VectorXd expand(const VectorXd& u) const {
        VectorXd r=VectorXd::Zero(dof.size());
        for(int i=0;i<dof.size();i++) if(dof[i]>=0) r[i]=u[dof[i]];
        return r;
    }

    void advance(VectorXd& q,VectorXd& velocity,double force,double dt,double* log) {
        const VectorXd old=q, predicted=q+dt*velocity;
        const VectorXd inertia=mass/(dt*dt);
        auto external=[&](const VectorXd& y) {
            return .5*(y-predicted).cwiseAbs2().dot(inertia)
                   -(rail<0 ? 0. : force*(y[rail]-old[rail]));
        };
        for(int iter=0;iter<50;iter++) {
            Entries H;
            VectorXd g(q.size());
            double E=evaluate(q,&g,&H)+external(q);
            if(!std::isfinite(E)) throw std::runtime_error("invalid current state");
            VectorXd r=reduce(g+inertia.cwiseProduct(q-predicted));
            if(rail>=0) r[0]-=force;
            log[0]=iter;
            log[1]=r.lpNorm<Infinity>();
            if(log[1]<1e-8) {
                velocity=(q-old)/dt;
                return;
            }
            VectorXd direction;
            for(int attempt=0;attempt<=1;attempt++) {
                if(attempt) {
                    log[4]++;
                    H.clear();
                    evaluate(q,&g,&H,true);
                }
                Entries R;
                R.reserve(H.size()+q.size());
                for(const auto& t:H) {
                    int i=dof[t.row()], j=dof[t.col()];
                    if(i>=0 && j>=0) R.emplace_back(i,j,t.value());
                }
                for(int i=0;i<q.size();i++)
                    if(dof[i]>=0) R.emplace_back(dof[i],dof[i],inertia[i]);
                PanelMatrix A(dim,dim);
                A.setFromTriplets(R.begin(),R.end());
                SimplicialLDLT<PanelMatrix> ldlt(A);
                if(ldlt.info()!=Success || ldlt.vectorD().minCoeff()<=0) continue;
                direction=ldlt.solve(-r);
                if(direction.allFinite() && r.dot(direction)<0) break;
                direction.resize(0);
            }
            if(!direction.size()) throw std::runtime_error("factorization");
            const VectorXd delta=expand(direction);
            bool accepted=false;
            for(double a=1;a>=1e-10;a*=.5) {
                VectorXd y=q+a*delta;
                double value=evaluate(y)+external(y);
                if(!std::isfinite(value)) log[3]++;
                else if(value<=E+1e-4*a*r.dot(direction)+1e-17) {
                    q=y;
                    accepted=true;
                    break;
                }
                log[2]++;
            }
            if(!accepted) throw std::runtime_error("line search");
        }
        throw std::runtime_error("iteration limit");
    }
    int rail=-1;
};

static thread_local std::string error;
extern "C" const char* last_error() { return error.c_str(); }

extern "C" int run_panel(int n,int m,const double* uv,const int* tri,
    const double* mass,const int* flags,int iso,double shear,int steps,
    double dt,const double* loads,double* xyz,double* stats) {
    int step=0;
    try {
        Panel p(n,m,uv,tri,mass,flags,iso,shear);
        VectorXd q=Map<VectorXd>(xyz,3*n), velocity=VectorXd::Zero(3*n);
        if(!steps) {
            // Prescribed shape. Return energy, gradient and H times a direction.
            VectorXd g(3*n);
            Entries H;
            stats[0]=p.evaluate(q,&g,&H);
            if(std::isfinite(stats[0])) {
                Map<VectorXd>(stats+1,3*n)=g;
                PanelMatrix A(3*n,3*n);
                A.setFromTriplets(H.begin(),H.end());
                Map<VectorXd>(stats+1+3*n,3*n)=A*Map<const VectorXd>(loads,3*n);
            }
            return 0;
        }
        for(;step<steps;step++) {
            if(p.rail<0) velocity.setZero(); // inertial regularization, no carry
            p.advance(q,velocity,loads[step],dt,stats+5*step);
            Map<VectorXd>(xyz+(step+1)*3*n,3*n)=q;
        }
        return 0;
    } catch(const std::exception& e) {
        error=e.what();
        return step+1;
    }
}

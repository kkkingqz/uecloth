        // Supplement the vertex-only guide near the end of the static search.
        if(pass>=passes-120) {
            for(int k=0;k<count+faces;k++) {
                const int degreeAtSample=k<count?2:3;
                const int* idsAtSample=k<count?edges+2*k:tri+3*(k-count);
                V center{};
                for(int j=0;j<degreeAtSample;j++) center=center+x[idsAtSample[j]];
                center=center*(1./degreeAtSample);
                Plane& s=samples[k];
                if(pass%6==0 || pass==passes-1) {
                    s={};
                    s.find(tree,0,center);
                }
                double move=.10-s.normal.dot(center-s.point);
                if(move>0.) for(int j=0;j<degreeAtSample;j++) {
                    V& p=x[idsAtSample[j]];
                    p=p+s.normal*min(.04,.7*move);
                }
            }
        }
